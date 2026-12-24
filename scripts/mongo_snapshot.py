import argparse
import json
import sys
from pathlib import Path

from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
SNAP_DIR = BASE_DIR / "data" / "mongo_snapshot"
SMARTPHONES_FILE = SNAP_DIR / "smartphones.json"
METADATA_FILE = SNAP_DIR / "cluster_metadata.json"

DEFAULT_URI = "mongodb://localhost:27017/"
DEFAULT_DB = "bigdata_phones"
COLL_PHONES = "smartphones"
COLL_META = "cluster_metadata"


def connect(uri: str) -> MongoClient:
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        return client
    except PyMongoError as exc:
        print(
            "[LỖI] Không thể kết nối tới MongoDB.\n"
            f"  URI: {uri}\n"
            f"  Chi tiết: {exc}\n"
            "  Hãy mở services.msc và đảm bảo dịch vụ 'MongoDB' đang ở trạng thái Running.",
            file=sys.stderr,
        )
        sys.exit(1)


def cmd_export(uri: str, db_name: str) -> None:
    client = connect(uri)
    try:
        db = client[db_name]
        phones = list(db[COLL_PHONES].find({}, {"_id": 0}).sort("phone_id", ASCENDING))
        metas = list(db[COLL_META].find({}))
    finally:
        client.close()

    if not phones:
        print(f"[LỖI] Collection {db_name}.{COLL_PHONES} đang rỗng, không có gì để xuất.", file=sys.stderr)
        sys.exit(1)
    if not metas:
        print(f"[LỖI] Collection {db_name}.{COLL_META} đang rỗng, không có gì để xuất.", file=sys.stderr)
        sys.exit(1)

    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    with SMARTPHONES_FILE.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(phones, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with METADATA_FILE.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(metas, f, ensure_ascii=False, indent=1)
        f.write("\n")

    print("=" * 68)
    print("ĐÃ XUẤT SNAPSHOT MONGODB THÀNH CÔNG")
    print("=" * 68)
    print(f"Database nguồn     : {db_name} ({uri})")
    print(f"smartphones.json   : {len(phones)} documents ({SMARTPHONES_FILE.stat().st_size:,} bytes)")
    print(f"cluster_metadata   : {len(metas)} documents ({METADATA_FILE.stat().st_size:,} bytes)")


def cmd_restore(uri: str, db_name: str) -> None:
    missing = [p for p in (SMARTPHONES_FILE, METADATA_FILE) if not p.exists()]
    if missing:
        names = ", ".join(str(p) for p in missing)
        print(
            f"[LỖI] Thiếu file snapshot: {names}\n"
            "  Hãy đảm bảo đã tải đầy đủ thư mục data/mongo_snapshot/ từ GitHub.",
            file=sys.stderr,
        )
        sys.exit(1)

    with SMARTPHONES_FILE.open("r", encoding="utf-8") as f:
        phones = json.load(f)
    with METADATA_FILE.open("r", encoding="utf-8") as f:
        metas = json.load(f)

    client = connect(uri)
    try:
        db = client[db_name]
        col_p = db[COLL_PHONES]
        col_m = db[COLL_META]

        col_p.drop()
        col_m.drop()

        if phones:
            col_p.insert_many(phones)
        if metas:
            col_m.insert_many(metas)

        col_p.create_index([("brand", ASCENDING)], name="idx_brand")
        col_p.create_index([("price_vnd", ASCENDING)], name="idx_price_vnd")
        col_p.create_index([("cluster_id", ASCENDING)], name="idx_cluster_id")
        col_p.create_index([("phone_id", ASCENDING)], name="idx_phone_id", unique=True)
        col_p.create_index([("segment_name", ASCENDING)], name="idx_segment_name")

        n_phones = col_p.count_documents({})
        n_metas = col_m.count_documents({})
        indexes = list(col_p.index_information().keys())
        dist = list(
            col_p.aggregate(
                [
                    {"$group": {"_id": "$cluster_id", "count": {"$sum": 1}}},
                    {"$sort": {"_id": 1}},
                ]
            )
        )
    finally:
        client.close()

    dist_str = ", ".join(f"Cụm {d['_id']}: {d['count']}" for d in dist)
    print("=" * 68)
    print("ĐÃ NẠP SNAPSHOT VÀO MONGODB THÀNH CÔNG")
    print("=" * 68)
    print(f"Database đích      : {db_name} ({uri})")
    print(f"smartphones        : {n_phones} documents")
    print(f"cluster_metadata   : {n_metas} documents")
    print(f"Indexes ({len(indexes)})       : {', '.join(indexes)}")
    print(f"Phân bố cụm        : {dist_str}")
    print("\nBây giờ có thể nhấp đúp start_web.bat để mở dashboard Streamlit!")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Xuất hoặc nạp snapshot dữ liệu MongoDB cho dự án phân cụm điện thoại."
    )
    parser.add_argument("action", choices=["export", "restore"], help="Hành động cần thực hiện")
    parser.add_argument("--uri", default=DEFAULT_URI, help=f"MongoDB URI (mặc định: {DEFAULT_URI})")
    parser.add_argument("--db", default=DEFAULT_DB, help=f"Tên database (mặc định: {DEFAULT_DB})")
    args = parser.parse_args()

    if args.action == "export":
        cmd_export(args.uri, args.db)
    else:
        cmd_restore(args.uri, args.db)


if __name__ == "__main__":
    main()
