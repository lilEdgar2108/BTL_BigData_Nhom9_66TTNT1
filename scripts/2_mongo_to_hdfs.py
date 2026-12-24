import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from pymongo import ASCENDING, MongoClient

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SCALER_PATH = DATA_DIR / "scaler_params.json"
NORMALIZED_PATH = DATA_DIR / "phones_normalized.txt"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"
COLLECTION_NAME = "smartphones"

HDFS_DIR = "/phone-input"
HDFS_TARGET = f"{HDFS_DIR}/phones_normalized.txt"

FEATURES = [
    "price_vnd",
    "ram_gb",
    "storage_gb",
    "battery_mah",
    "camera_mp",
]


def fetch_features_from_mongo() -> np.ndarray:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    try:
        client.admin.command("ping")
        col = client[DB_NAME][COLLECTION_NAME]
        projection = {
            "_id": 0,
            "phone_id": 1,
            "price_vnd": 1,
            "specs.ram_gb": 1,
            "specs.storage_gb": 1,
            "specs.battery_mah": 1,
            "specs.camera_mp": 1,
        }
        docs = list(col.find({}, projection).sort("phone_id", ASCENDING))
    finally:
        client.close()

    if not docs:
        raise RuntimeError(
            f"Collection {DB_NAME}.{COLLECTION_NAME} không có document nào!"
        )

    rows: list[list[float]] = []
    for doc in docs:
        phone_id = doc.get("phone_id", "<unknown>")
        specs = doc.get("specs") or {}
        raw_values = [
            doc.get("price_vnd"),
            specs.get("ram_gb"),
            specs.get("storage_gb"),
            specs.get("battery_mah"),
            specs.get("camera_mp"),
        ]
        if any(v is None for v in raw_values):
            raise ValueError(
                f"Document {phone_id} thiếu giá trị ở 1 trong 5 đặc trưng: {raw_values}"
            )
        try:
            float_row = [float(v) for v in raw_values]
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Document {phone_id} có giá trị không hợp lệ: {raw_values}"
            ) from exc
        rows.append(float_row)

    matrix = np.array(rows, dtype=np.float64)
    if not np.isfinite(matrix).all():
        raise ValueError("Dữ liệu gốc từ MongoDB chứa giá trị NaN hoặc Inf!")
    return matrix


def minmax_normalize(matrix: np.ndarray) -> tuple[np.ndarray, dict]:
    mins = matrix.min(axis=0)
    maxs = matrix.max(axis=0)
    ranges = maxs - mins

    for name, range_val in zip(FEATURES, ranges):
        if range_val <= 0:
            raise ValueError(
                f"Đặc trưng '{name}' có max <= min (range = {range_val}), không thể chuẩn hóa Min-Max!"
            )

    normalized = (matrix - mins) / ranges

    if not np.isfinite(normalized).all():
        raise ValueError("Kết quả chuẩn hóa chứa giá trị NaN hoặc Inf!")
    if normalized.min() < 0.0 or normalized.max() > 1.0:
        raise ValueError(
            f"Giá trị chuẩn hóa vượt ngoài [0, 1]: min={normalized.min()}, max={normalized.max()}"
        )

    scaler_params = {
        "features": FEATURES,
        "min": {name: float(val) for name, val in zip(FEATURES, mins)},
        "max": {name: float(val) for name, val in zip(FEATURES, maxs)},
        "num_records": int(matrix.shape[0]),
    }
    return normalized, scaler_params


def save_outputs(normalized: np.ndarray, scaler_params: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with SCALER_PATH.open("w", encoding="utf-8") as f:
        json.dump(scaler_params, f, ensure_ascii=False, indent=2)

    # Xuất không header, không BOM, xuống dòng kiểu Unix LF (\n)
    with NORMALIZED_PATH.open("w", encoding="utf-8", newline="\n") as f:
        for row in normalized:
            line = ",".join(f"{val:.6f}" for val in row)
            f.write(line + "\n")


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
        "Không tìm thấy lệnh 'hdfs' (hdfs.cmd). Hãy kiểm tra biến môi trường HADOOP_HOME và PATH."
    )


def run_hdfs_command(hdfs_cmd: str, args: list[str]) -> subprocess.CompletedProcess:
    cmd = [hdfs_cmd] + args
    try:
        return subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.CalledProcessError as exc:
        print(f"LỖI khi chạy lệnh HDFS: {' '.join(cmd)}", file=sys.stderr)
        if exc.stdout:
            print(f"STDOUT:\n{exc.stdout}", file=sys.stderr)
        if exc.stderr:
            print(f"STDERR:\n{exc.stderr}", file=sys.stderr)
        raise


def upload_to_hdfs(local_path: Path, hdfs_dir: str, hdfs_target: str) -> None:
    hdfs_cmd = find_hdfs_command()
    run_hdfs_command(hdfs_cmd, ["dfs", "-mkdir", "-p", hdfs_dir])
    run_hdfs_command(hdfs_cmd, ["dfs", "-put", "-f", str(local_path), hdfs_target])


def main() -> None:
    matrix = fetch_features_from_mongo()
    normalized, scaler_params = minmax_normalize(matrix)
    save_outputs(normalized, scaler_params)
    upload_to_hdfs(NORMALIZED_PATH, HDFS_DIR, HDFS_TARGET)

    print("=" * 72)
    print("BÁO CÁO XUẤT DỮ LIỆU TỪ MONGODB SANG HDFS (MIN-MAX SCALING)")
    print("=" * 72)
    print(f"Nguồn MongoDB     : {MONGO_URI} ({DB_NAME}.{COLLECTION_NAME})")
    print(f"Số bản ghi        : {scaler_params['num_records']}")
    print(f"Thứ tự đặc trưng  : {', '.join(FEATURES)}")
    print(f"File scaler       : {SCALER_PATH}")
    print(f"File chuẩn hóa    : {NORMALIZED_PATH}")
    print(f"Đích trên HDFS    : {HDFS_TARGET}")

    print("\n--- THÔNG SỐ MIN / MAX (DÙNG ĐỂ KHÔI PHỤC GIÁ TRỊ GỐC) ---")
    print(f"{'Đặc trưng':<16} {'Min':>15} {'Max':>15}")
    print("-" * 48)
    for feat in FEATURES:
        print(
            f"{feat:<16} {scaler_params['min'][feat]:>15,.2f} {scaler_params['max'][feat]:>15,.2f}"
        )

    print("\n--- 5 DÒNG ĐẦU CỦA phones_normalized.txt ---")
    with NORMALIZED_PATH.open("r", encoding="utf-8") as f:
        for _ in range(5):
            line = f.readline()
            if not line:
                break
            print(line.rstrip("\n"))

    print("\nHoàn tất xuất file và đẩy lên HDFS!")


if __name__ == "__main__":
    main()
