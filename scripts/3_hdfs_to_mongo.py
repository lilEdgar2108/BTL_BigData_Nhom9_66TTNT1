import csv
import io
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from pymongo import ASCENDING, MongoClient, UpdateOne
from sklearn.metrics import silhouette_score

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SCALER_PATH = DATA_DIR / "scaler_params.json"
SUMMARY_JSON_PATH = DATA_DIR / "cluster_summary.json"
HISTORY_CSV_PATH = DATA_DIR / "kmeans_history.csv"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"
COLLECTION_NAME = "smartphones"
META_COLLECTION_NAME = "cluster_metadata"

HDFS_CENTROIDS = "/phone-kmeans/final_centroids.txt"
HDFS_HISTORY = "/phone-kmeans/history.csv"
HDFS_ASSIGNMENTS = "/phone-kmeans/final_assignments/part-r-00000"

SEGMENT_NAMES = {
    0: "Phổ thông - Giá rẻ",
    1: "Tầm trung - Đa năng",
    2: "Cận cao cấp - Hiệu năng cao",
    3: "Cao cấp - Flagship",
}


def find_hdfs_command() -> str:
    hdfs_cmd = shutil.which("hdfs") or shutil.which("hdfs.cmd")
    if hdfs_cmd:
        return hdfs_cmd

    hadoop_home = os.environ.get("HADOOP_HOME")
    if hadoop_home:
        candidate = Path(hadoop_home) / "bin" / "hdfs.cmd"
        if candidate.exists():
            return str(candidate)

    raise FileNotFoundError(
        "Không tìm thấy lệnh 'hdfs' (hdfs.cmd). Hãy kiểm tra HADOOP_HOME và PATH."
    )


def read_hdfs_text(hdfs_cmd: str, hdfs_path: str) -> str:
    cmd = [hdfs_cmd, "dfs", "-cat", hdfs_path]
    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return result.stdout
    except subprocess.CalledProcessError as exc:
        print(f"LỖI khi đọc file HDFS: {' '.join(cmd)}", file=sys.stderr)
        if exc.stdout:
            print(f"STDOUT:\n{exc.stdout}", file=sys.stderr)
        if exc.stderr:
            print(f"STDERR:\n{exc.stderr}", file=sys.stderr)
        raise


def get_segment_name(cluster_id: int, total_k: int) -> str:
    if total_k == 4 and cluster_id in SEGMENT_NAMES:
        return SEGMENT_NAMES[cluster_id]
    return f"Phân khúc {cluster_id}"


def parse_centroids(text: str) -> list[dict]:
    centroids = []
    for raw_line in text.strip().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            raise ValueError(f"Dòng centroid không hợp lệ: {line}")
        cluster_id = int(parts[0].strip())
        norm_vec = [float(x) for x in parts[1].strip().split(",")]
        count = int(parts[2].strip())
        centroids.append(
            {
                "cluster_id": cluster_id,
                "centroid_norm": norm_vec,
                "count": count,
            }
        )
    centroids.sort(key=lambda c: c["cluster_id"])
    return centroids


def parse_history(text: str) -> list[dict]:
    history = []
    reader = csv.DictReader(io.StringIO(text.strip()))
    for row in reader:
        history.append(
            {
                "iteration": int(row["iteration"]),
                "sse": float(row["sse"]),
                "max_shift": float(row["max_shift"]),
            }
        )
    return history


def parse_assignments(text: str) -> list[dict]:
    assignments = []
    for raw_line in text.strip().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 4:
            raise ValueError(f"Dòng assignment không hợp lệ: {line}")
        idx = int(parts[0].strip())
        cluster_id = int(parts[1].strip())
        dist = float(parts[2].strip())
        vec = [float(x) for x in parts[3].strip().split(",")]
        assignments.append(
            {
                "index": idx,
                "cluster_id": cluster_id,
                "dist_to_centroid": dist,
                "features_norm": vec,
            }
        )

    assignments.sort(key=lambda item: item["index"])
    expected_indices = list(range(len(assignments)))
    actual_indices = [item["index"] for item in assignments]
    if actual_indices != expected_indices:
        raise ValueError(
            "Chỉ số dòng trong final_assignments không liên tục từ 0..N-1!"
        )
    return assignments


def denormalize_vector(norm_vec: list[float], features: list[str], scaler: dict) -> dict:
    result = {}
    for feat, val in zip(features, norm_vec):
        min_v = float(scaler["min"][feat])
        max_v = float(scaler["max"][feat])
        result[feat] = round(val * (max_v - min_v) + min_v, 2)
    return result


def main() -> None:
    if not SCALER_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy file scaler: {SCALER_PATH}")

    scaler = json.loads(SCALER_PATH.read_text(encoding="utf-8"))
    features = scaler["features"]

    hdfs_cmd = find_hdfs_command()
    centroids_txt = read_hdfs_text(hdfs_cmd, HDFS_CENTROIDS)
    history_txt = read_hdfs_text(hdfs_cmd, HDFS_HISTORY)
    assignments_txt = read_hdfs_text(hdfs_cmd, HDFS_ASSIGNMENTS)

    centroids = parse_centroids(centroids_txt)
    history = parse_history(history_txt)
    assignments = parse_assignments(assignments_txt)

    total_k = len(centroids)
    if total_k == 0 or len(assignments) == 0:
        raise RuntimeError("Dữ liệu kết quả phân cụm từ HDFS rỗng!")

    # Compute clustering quality metrics
    X = np.array([a["features_norm"] for a in assignments], dtype=np.float64)
    labels = np.array([a["cluster_id"] for a in assignments], dtype=np.int64)
    dists = np.array([a["dist_to_centroid"] for a in assignments], dtype=np.float64)
    final_sse = float(np.sum(dists ** 2))
    sil_score = float(silhouette_score(X, labels))

    # Save local copy of history CSV (Unix LF, no BOM)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_CSV_PATH.write_text(history_txt.strip() + "\n", encoding="utf-8", newline="\n")

    # Connect to MongoDB and bulk update smartphone documents
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    try:
        client.admin.command("ping")
        db = client[DB_NAME]
        col = db[COLLECTION_NAME]
        meta_col = db[META_COLLECTION_NAME]

        phone_docs = list(
            col.find({}, {"_id": 0, "phone_id": 1}).sort("phone_id", ASCENDING)
        )
        if len(phone_docs) != len(assignments):
            raise ValueError(
                f"Lệch số bản ghi! MongoDB có {len(phone_docs)} document "
                f"nhưng HDFS có {len(assignments)} dòng assignment."
            )

        bulk_ops = []
        for phone_doc, assign in zip(phone_docs, assignments):
            cid = assign["cluster_id"]
            seg_name = get_segment_name(cid, total_k)
            bulk_ops.append(
                UpdateOne(
                    {"phone_id": phone_doc["phone_id"]},
                    {
                        "$set": {
                            "cluster_id": cid,
                            "segment_name": seg_name,
                            "dist_to_centroid": round(assign["dist_to_centroid"], 6),
                        }
                    },
                )
            )

        bulk_result = col.bulk_write(bulk_ops, ordered=True)
        col.create_index([("cluster_id", ASCENDING)], name="idx_cluster_id")
        col.create_index([("segment_name", ASCENDING)], name="idx_segment_name")

        # Verify no nulls remain
        total_docs = col.count_documents({})
        null_cluster = col.count_documents({"cluster_id": None})
        null_segment = col.count_documents({"segment_name": None})

        # Aggregate cluster stats directly from MongoDB
        stats_pipeline = [
            {
                "$group": {
                    "_id": "$cluster_id",
                    "segment_name": {"$first": "$segment_name"},
                    "count": {"$sum": 1},
                    "avg_price_vnd": {"$avg": "$price_vnd"},
                    "min_price_vnd": {"$min": "$price_vnd"},
                    "max_price_vnd": {"$max": "$price_vnd"},
                    "avg_ram_gb": {"$avg": "$specs.ram_gb"},
                    "avg_storage_gb": {"$avg": "$specs.storage_gb"},
                    "avg_battery_mah": {"$avg": "$specs.battery_mah"},
                    "avg_camera_mp": {"$avg": "$specs.camera_mp"},
                    "avg_screen_inch": {"$avg": "$specs.screen_inch"},
                }
            },
            {"$sort": {"_id": 1}},
        ]
        agg_stats = {item["_id"]: item for item in col.aggregate(stats_pipeline)}

        clusters_summary = []
        for c in centroids:
            cid = c["cluster_id"]
            seg_name = get_segment_name(cid, total_k)
            st = agg_stats[cid]

            top_brands = list(
                col.aggregate(
                    [
                        {"$match": {"cluster_id": cid}},
                        {"$group": {"_id": "$brand", "count": {"$sum": 1}}},
                        {"$sort": {"count": -1, "_id": 1}},
                        {"$limit": 3},
                    ]
                )
            )
            rep_doc = col.find_one(
                {"cluster_id": cid},
                {
                    "_id": 0,
                    "phone_id": 1,
                    "brand": 1,
                    "model": 1,
                    "price_vnd": 1,
                    "specs": 1,
                    "dist_to_centroid": 1,
                },
                sort=[("dist_to_centroid", ASCENDING)],
            )

            centroid_orig = denormalize_vector(c["centroid_norm"], features, scaler)
            clusters_summary.append(
                {
                    "cluster_id": cid,
                    "segment_name": seg_name,
                    "count": int(st["count"]),
                    "share_pct": round(st["count"] * 100.0 / total_docs, 2),
                    "centroid_norm": {
                        f: round(v, 6) for f, v in zip(features, c["centroid_norm"])
                    },
                    "centroid_original": centroid_orig,
                    "stats_mongo": {
                        "avg_price_vnd": round(st["avg_price_vnd"], 0),
                        "min_price_vnd": int(st["min_price_vnd"]),
                        "max_price_vnd": int(st["max_price_vnd"]),
                        "avg_ram_gb": round(st["avg_ram_gb"], 2),
                        "avg_storage_gb": round(st["avg_storage_gb"], 2),
                        "avg_battery_mah": round(st["avg_battery_mah"], 0),
                        "avg_camera_mp": round(st["avg_camera_mp"], 2),
                        "avg_screen_inch": round(st["avg_screen_inch"], 2),
                    },
                    "top_brands": [
                        {"brand": b["_id"], "count": int(b["count"])}
                        for b in top_brands
                    ],
                    "representative_phone": rep_doc,
                }
            )

        meta_doc = {
            "_id": "latest_kmeans_run",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "algorithm": "Hadoop MapReduce K-Means (Java 11)",
            "k": total_k,
            "num_records": total_docs,
            "iterations_run": len(history),
            "final_sse": round(final_sse, 6),
            "silhouette_score": round(sil_score, 4),
            "features": features,
            "hdfs_sources": {
                "centroids": HDFS_CENTROIDS,
                "history": HDFS_HISTORY,
                "assignments": HDFS_ASSIGNMENTS,
            },
            "history": history,
            "clusters": clusters_summary,
        }

        meta_col.replace_one({"_id": "latest_kmeans_run"}, meta_doc, upsert=True)

        # Save local JSON copy for Streamlit & reporting
        SUMMARY_JSON_PATH.write_text(
            json.dumps(meta_doc, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Fetch 2 sample updated documents directly from MongoDB
        samples = list(
            col.find({}, {"_id": 0}).sort("phone_id", ASCENDING).limit(2)
        )
    finally:
        client.close()

    print("=" * 78)
    print("BÁO CÁO CẬP NHẬT KẾT QUẢ PHÂN CỤM TỪ HDFS VÀO MONGODB")
    print("=" * 78)
    print(f"MongoDB           : {MONGO_URI} ({DB_NAME}.{COLLECTION_NAME})")
    print(f"Metadata coll     : {DB_NAME}.{META_COLLECTION_NAME} (_id='latest_kmeans_run')")
    print(f"Matched / Modified: {bulk_result.matched_count} / {bulk_result.modified_count}")
    print(f"Tổng document DB  : {total_docs}")
    print(f"Còn null cluster  : {null_cluster} | Còn null segment: {null_segment}")
    print(f"Số vòng lặp       : {len(history)}")
    print(f"Final SSE         : {final_sse:.6f}")
    print(f"Silhouette Score  : {sil_score:.4f}")
    print(f"File summary JSON : {SUMMARY_JSON_PATH}")
    print(f"File history CSV  : {HISTORY_CSV_PATH}")

    print("\n--- THỐNG KÊ 4 PHÂN KHÚC (ĐỌC TRỰC TIẾP TỪ MONGODB) ---")
    print(
        f"{'Cụm':<4} {'Phân khúc':<28} {'SL':>4} {'Tỷ lệ':>6} "
        f"{'Giá TB (VNĐ)':>13} {'RAM':>5} {'ROM':>6} {'Pin':>7} {'Cam':>6}"
    )
    print("-" * 88)
    for cl in clusters_summary:
        sm = cl["stats_mongo"]
        print(
            f"{cl['cluster_id']:<4} {cl['segment_name']:<28} "
            f"{cl['count']:>4} {cl['share_pct']:>5.1f}% "
            f"{sm['avg_price_vnd']:>13,.0f} {sm['avg_ram_gb']:>5.1f} "
            f"{sm['avg_storage_gb']:>6.1f} {sm['avg_battery_mah']:>7,.0f} "
            f"{sm['avg_camera_mp']:>6.1f}"
        )

    print("\n--- TOP 3 HÃNG & MẪU ĐẠI DIỆN (GẦN TÂM CỤM NHẤT) ---")
    for cl in clusters_summary:
        brands_str = ", ".join(
            f"{b['brand']} ({b['count']})" for b in cl["top_brands"]
        )
        rep = cl["representative_phone"]
        rep_str = (
            f"{rep['phone_id']} {rep['brand']} {rep['model']} "
            f"({rep['price_vnd']:,.0f} VNĐ, dist={rep['dist_to_centroid']:.4f})"
        )
        print(f"Cụm {cl['cluster_id']} [{cl['segment_name']}]:")
        print(f"  Top 3 hãng  : {brands_str}")
        print(f"  Mẫu đại diện: {rep_str}")

    print("\n--- 2 DOCUMENT MẪU SAU CẬP NHẬT ---")
    print(json.dumps(samples, ensure_ascii=False, indent=2))
    print("\nHoàn tất Bước 5!")


if __name__ == "__main__":
    main()
