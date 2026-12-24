import json
import sys
from pathlib import Path

import pandas as pd
from pymongo import ASCENDING, MongoClient

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DATASET_SOURCE_URL = (
    "https://raw.githubusercontent.com/adas754/sql_notes_1/main/smartphones_cleaned_v6.csv"
)
BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CSV_PATH = BASE_DIR / "data" / "smartphones_raw.csv"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"
COLLECTION_NAME = "smartphones"
INR_TO_VND_RATE = 300

BRAND_MAP = {
    "apple": "Apple",
    "samsung": "Samsung",
    "xiaomi": "Xiaomi",
    "oppo": "Oppo",
    "vivo": "Vivo",
    "realme": "Realme",
    "oneplus": "OnePlus",
    "iqoo": "iQOO",
    "poco": "POCO",
    "lg": "LG",
    "zte": "ZTE",
    "tcl": "TCL",
    "cat": "CAT",
    "ikall": "iKall",
    "leeco": "LeEco",
    "letv": "LeTV",
    "lyf": "LYF",
    "blu": "BLU",
}


def normalize_brand(raw_brand: object) -> str:
    key = str(raw_brand).strip().lower()
    if key in BRAND_MAP:
        return BRAND_MAP[key]
    return key.title()


def normalize_os(raw_os: object) -> str:
    if pd.isna(raw_os):
        return "Other"
    key = str(raw_os).strip().lower()
    if key == "android":
        return "Android"
    if key == "ios":
        return "iOS"
    return "Other"


def is_truthy(val: object) -> bool:
    if pd.isna(val):
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    return str(val).strip().lower() in {"true", "1", "yes", "y"}


def build_features(row: pd.Series) -> list[str]:
    features: list[str] = []
    if is_truthy(row.get("has_5g")):
        features.append("5G")
    if is_truthy(row.get("has_nfc")):
        features.append("NFC")
    if is_truthy(row.get("fast_charging_available")):
        features.append("Fast Charging")
    if is_truthy(row.get("has_ir_blaster")):
        features.append("IR Blaster")
    return features


def clean_and_transform(csv_path: Path) -> tuple[int, list[dict]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file dữ liệu gốc: {csv_path}")

    df = pd.read_csv(csv_path)
    raw_count = len(df)

    numeric_cols = [
        "price",
        "ram_capacity",
        "internal_memory",
        "battery_capacity",
        "primary_camera_rear",
        "screen_size",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=numeric_cols + ["brand_name", "model"]).copy()

    # Compute price_vnd (INR * 300)
    df["price_vnd"] = (df["price"] * INR_TO_VND_RATE).round().astype("int64")

    # Remove invalid (<= 0) and extreme outliers
    df = df[
        (df["price"] > 0)
        & (df["price_vnd"] >= 1_000_000)
        & (df["price_vnd"] <= 60_000_000)
        & (df["ram_capacity"] >= 2)
        & (df["ram_capacity"] <= 24)
        & (df["internal_memory"] > 0)
        & (df["battery_capacity"] >= 1500)
        & (df["battery_capacity"] <= 7000)
        & (df["primary_camera_rear"] > 0)
        & (df["screen_size"] > 0)
    ].copy()

    df = df.reset_index(drop=True)

    documents: list[dict] = []
    for idx, row in df.iterrows():
        cam = float(row["primary_camera_rear"])
        camera_mp = int(cam) if cam.is_integer() else round(cam, 1)

        doc = {
            "phone_id": f"SP{idx + 1:04d}",
            "brand": normalize_brand(row["brand_name"]),
            "model": str(row["model"]).strip(),
            "price_vnd": int(row["price_vnd"]),
            "specs": {
                "ram_gb": int(row["ram_capacity"]),
                "storage_gb": int(row["internal_memory"]),
                "battery_mah": int(row["battery_capacity"]),
                "camera_mp": camera_mp,
                "screen_inch": round(float(row["screen_size"]), 2),
            },
            "features": build_features(row),
            "os": normalize_os(row.get("os")),
            "cluster_id": None,
            "segment_name": None,
        }
        documents.append(doc)

    return raw_count, documents


def main() -> None:
    raw_count, documents = clean_and_transform(RAW_CSV_PATH)
    if not documents:
        raise RuntimeError("Không có bản ghi hợp lệ nào sau khi làm sạch!")

    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")

    db = client[DB_NAME]
    col = db[COLLECTION_NAME]

    # Reset collection to avoid duplicates when re-running
    col.drop()
    col.insert_many(documents)

    # Create indexes
    col.create_index([("brand", ASCENDING)], name="idx_brand")
    col.create_index([("price_vnd", ASCENDING)], name="idx_price_vnd")
    col.create_index([("cluster_id", ASCENDING)], name="idx_cluster_id")
    col.create_index([("phone_id", ASCENDING)], name="idx_phone_id", unique=True)

    total_in_db = col.count_documents({})
    dropped_count = raw_count - total_in_db

    print("=" * 72)
    print("BÁO CÁO IMPORT DỮ LIỆU ĐIỆN THOẠI VÀO MONGODB")
    print("=" * 72)
    print(f"Nguồn dataset     : {DATASET_SOURCE_URL}")
    print(f"File gốc          : {RAW_CSV_PATH}")
    print(f"Quy đổi tiền tệ   : INR -> VNĐ (tỷ giá 1 INR = {INR_TO_VND_RATE} VNĐ)")
    print(f"Số dòng gốc       : {raw_count}")
    print(f"Số dòng đã loại   : {dropped_count}")
    print(f"Tổng document DB  : {total_in_db} ({DB_NAME}.{COLLECTION_NAME})")
    print(f"Indexes đã tạo    : {list(col.index_information().keys())}")

    # Min / Max / Avg of 5 core numeric features from MongoDB aggregation
    stats_pipeline = [
        {
            "$group": {
                "_id": None,
                "price_min": {"$min": "$price_vnd"},
                "price_max": {"$max": "$price_vnd"},
                "price_avg": {"$avg": "$price_vnd"},
                "ram_min": {"$min": "$specs.ram_gb"},
                "ram_max": {"$max": "$specs.ram_gb"},
                "ram_avg": {"$avg": "$specs.ram_gb"},
                "storage_min": {"$min": "$specs.storage_gb"},
                "storage_max": {"$max": "$specs.storage_gb"},
                "storage_avg": {"$avg": "$specs.storage_gb"},
                "battery_min": {"$min": "$specs.battery_mah"},
                "battery_max": {"$max": "$specs.battery_mah"},
                "battery_avg": {"$avg": "$specs.battery_mah"},
                "camera_min": {"$min": "$specs.camera_mp"},
                "camera_max": {"$max": "$specs.camera_mp"},
                "camera_avg": {"$avg": "$specs.camera_mp"},
            }
        }
    ]
    stats = list(col.aggregate(stats_pipeline))[0]

    print("\n--- THỐNG KÊ 5 ĐẶC TRƯNG SỐ (ĐỌC TỪ MONGODB) ---")
    print(f"{'Đặc trưng':<20} {'Min':>15} {'Max':>15} {'Trung bình':>15}")
    print("-" * 68)
    print(
        f"{'price_vnd (VNĐ)':<20} "
        f"{stats['price_min']:>15,.0f} "
        f"{stats['price_max']:>15,.0f} "
        f"{stats['price_avg']:>15,.0f}"
    )
    print(
        f"{'ram_gb (GB)':<20} "
        f"{stats['ram_min']:>15,.1f} "
        f"{stats['ram_max']:>15,.1f} "
        f"{stats['ram_avg']:>15,.2f}"
    )
    print(
        f"{'storage_gb (GB)':<20} "
        f"{stats['storage_min']:>15,.1f} "
        f"{stats['storage_max']:>15,.1f} "
        f"{stats['storage_avg']:>15,.2f}"
    )
    print(
        f"{'battery_mah (mAh)':<20} "
        f"{stats['battery_min']:>15,.0f} "
        f"{stats['battery_max']:>15,.0f} "
        f"{stats['battery_avg']:>15,.2f}"
    )
    print(
        f"{'camera_mp (MP)':<20} "
        f"{stats['camera_min']:>15,.1f} "
        f"{stats['camera_max']:>15,.1f} "
        f"{stats['camera_avg']:>15,.2f}"
    )

    # Top 5 brands
    top_brands_pipeline = [
        {"$group": {"_id": "$brand", "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "_id": 1}},
        {"$limit": 5},
    ]
    print("\n--- TOP 5 HÃNG ĐIỆN THOẠI NHIỀU MẪU NHẤT ---")
    for rank, item in enumerate(col.aggregate(top_brands_pipeline), start=1):
        print(f"{rank}. {item['_id']:<12}: {item['count']} mẫu")

    # 2 sample documents directly from MongoDB
    print("\n--- 2 DOCUMENT MẪU (ĐỌC TRỰC TIẾP TỪ MONGODB) ---")
    samples = list(col.find({}, {"_id": 0}).limit(2))
    print(json.dumps(samples, ensure_ascii=False, indent=2))

    client.close()


if __name__ == "__main__":
    main()
