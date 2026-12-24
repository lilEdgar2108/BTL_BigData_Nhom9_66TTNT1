import json
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CHARTS_DIR = BASE_DIR / "charts"
SCALER_PATH = DATA_DIR / "scaler_params.json"
HISTORY_CSV_PATH = DATA_DIR / "kmeans_history.csv"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"
COLLECTION_NAME = "smartphones"
META_COLLECTION_NAME = "cluster_metadata"

CLUSTER_COLORS = {
    0: "#2E86AB",
    1: "#2A9D8F",
    2: "#F4A261",
    3: "#E63946",
}

AXIS_OPTIONS = {
    "Giá bán (triệu VNĐ)": ("price_mil", "price_vnd", 1e-6),
    "RAM (GB)": ("ram_gb", "ram_gb", 1.0),
    "Bộ nhớ trong (GB)": ("storage_gb", "storage_gb", 1.0),
    "Dung lượng pin (mAh)": ("battery_mah", "battery_mah", 1.0),
    "Camera chính (MP)": ("camera_mp", "camera_mp", 1.0),
}

st.set_page_config(
    page_title="Phân cụm Điện thoại | Big Data Nhóm 9",
    page_icon="📱",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .main-header {
        background: linear-gradient(120deg, #1D3557 0%, #2A9D8F 100%);
        color: white;
        padding: 1.25rem 1.6rem;
        border-radius: 14px;
        margin-bottom: 1.1rem;
        box-shadow: 0 4px 14px rgba(29, 53, 87, 0.16);
    }
    .main-header h1 {
        margin: 0;
        font-size: 1.75rem;
        font-weight: 700;
        color: white;
    }
    .main-header p {
        margin: 0.35rem 0 0 0;
        font-size: 0.96rem;
        opacity: 0.93;
        color: #F1F5F9;
    }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-top: 5px solid #1D3557;
        border-radius: 12px;
        padding: 1rem 1.1rem;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
        height: 100%;
    }
    .kpi-badge {
        font-size: 0.78rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.03em;
        margin-bottom: 0.25rem;
    }
    .kpi-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #111827;
        margin-bottom: 0.35rem;
    }
    .kpi-value {
        font-size: 1.65rem;
        font-weight: 800;
        color: #1D3557;
        line-height: 1.15;
    }
    .kpi-sub {
        font-size: 0.85rem;
        color: #4B5563;
        margin-top: 0.45rem;
        line-height: 1.45;
    }
    .flow-container {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: center;
        gap: 0.5rem;
        margin: 1rem 0 1.4rem 0;
    }
    .flow-box {
        background: #F8FAFC;
        border: 1.5px solid #CBD5E1;
        border-radius: 10px;
        padding: 0.75rem 0.95rem;
        text-align: center;
        min-width: 145px;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    }
    .flow-box.highlight {
        background: #ECFEFF;
        border-color: #0891B2;
    }
    .flow-box.hadoop {
        background: #FEF3C7;
        border-color: #D97706;
    }
    .flow-box.mongo {
        background: #ECFDF5;
        border-color: #059669;
    }
    .flow-title {
        font-weight: 700;
        font-size: 0.9rem;
        color: #0F172A;
    }
    .flow-desc {
        font-size: 0.78rem;
        color: #475569;
        margin-top: 0.2rem;
    }
    .flow-arrow {
        font-size: 1.4rem;
        font-weight: 700;
        color: #64748B;
    }
    .pred-banner {
        border-radius: 12px;
        padding: 1.15rem 1.35rem;
        color: white;
        margin-bottom: 1rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_mongo_client() -> MongoClient:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    client.admin.command("ping")
    return client


def load_scaler() -> dict:
    if not SCALER_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {SCALER_PATH}")
    return json.loads(SCALER_PATH.read_text(encoding="utf-8"))


def fetch_metadata(client: MongoClient) -> dict:
    meta = client[DB_NAME][META_COLLECTION_NAME].find_one({"_id": "latest_kmeans_run"})
    if not meta:
        raise RuntimeError(
            "Chưa có document 'latest_kmeans_run' trong collection cluster_metadata. "
            "Hãy chạy scripts/3_hdfs_to_mongo.py trước."
        )
    return meta


def fetch_cluster_kpis(client: MongoClient) -> list[dict]:
    col = client[DB_NAME][COLLECTION_NAME]
    pipeline = [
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
            }
        },
        {"$sort": {"_id": 1}},
    ]
    return list(col.aggregate(pipeline))


def docs_to_dataframe(docs: list[dict]) -> pd.DataFrame:
    rows = []
    for d in docs:
        specs = d.get("specs") or {}
        rows.append(
            {
                "phone_id": d.get("phone_id"),
                "brand": d.get("brand"),
                "model": d.get("model"),
                "price_vnd": int(d.get("price_vnd", 0)),
                "price_mil": round(float(d.get("price_vnd", 0)) / 1_000_000.0, 2),
                "ram_gb": float(specs.get("ram_gb", 0)),
                "storage_gb": float(specs.get("storage_gb", 0)),
                "battery_mah": int(specs.get("battery_mah", 0)),
                "camera_mp": float(specs.get("camera_mp", 0)),
                "screen_inch": float(specs.get("screen_inch", 0)),
                "os": d.get("os", "Other"),
                "features": ", ".join(d.get("features") or []),
                "cluster_id": int(d["cluster_id"]) if d.get("cluster_id") is not None else -1,
                "segment_name": d.get("segment_name") or "Chưa phân cụm",
                "dist_to_centroid": float(d.get("dist_to_centroid", 0.0)),
            }
        )
    return pd.DataFrame(rows)


def normalize_input(raw_vals: dict, scaler: dict) -> np.ndarray:
    features = scaler["features"]
    norm = []
    for feat in features:
        min_v = float(scaler["min"][feat])
        max_v = float(scaler["max"][feat])
        norm.append((float(raw_vals[feat]) - min_v) / (max_v - min_v))
    return np.array(norm, dtype=np.float64)


def main() -> None:
    st.markdown(
        """
        <div class="main-header">
            <h1>📱 Dashboard Phân Cụm Điện Thoại Di Động — Big Data (Nhóm 9)</h1>
            <p>Pipeline thực tế: MongoDB → HDFS → Hadoop MapReduce K-Means (Java 11) → MongoDB → Streamlit</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        client = get_mongo_client()
        col = client[DB_NAME][COLLECTION_NAME]
        meta = fetch_metadata(client)
        scaler = load_scaler()
        kpis = fetch_cluster_kpis(client)
        all_docs = list(col.find({}, {"_id": 0}).sort("phone_id", ASCENDING))
        df_all = docs_to_dataframe(all_docs)
    except (PyMongoError, FileNotFoundError, RuntimeError) as exc:
        st.error(
            f"Không thể kết nối MongoDB hoặc thiếu dữ liệu dự án.\n\n"
            f"Chi tiết: `{exc}`\n\n"
            "Hãy đảm bảo dịch vụ Windows **MongoDB** đang chạy (`127.0.0.1:27017`) và đã chạy đủ Bước 1–5."
        )
        st.stop()

    total_records = int(len(df_all))
    clusters_meta = sorted(meta["clusters"], key=lambda c: c["cluster_id"])
    color_domain = [f"Cụm {c['cluster_id']}: {c['segment_name']}" for c in clusters_meta]
    color_range = [CLUSTER_COLORS.get(c["cluster_id"], "#6C757D") for c in clusters_meta]
    label_map = {c["cluster_id"]: f"Cụm {c['cluster_id']}: {c['segment_name']}" for c in clusters_meta}
    df_all["cluster_label"] = df_all["cluster_id"].map(label_map)

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "📊 Tổng quan & Biểu đồ",
            "🔍 Tra cứu dữ liệu MongoDB",
            "🤖 Dự đoán phân khúc máy mới",
            "🏗️ Kiến trúc & Thông số Hadoop",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 1: TỔNG QUAN & BIỂU ĐỒ
    # ------------------------------------------------------------------
    with tab1:
        st.subheader("Tổng quan 4 phân khúc (MongoDB Aggregation)")
        kpi_cols = st.columns(len(kpis))
        for col_ui, k in zip(kpi_cols, kpis):
            cid = int(k["_id"])
            color = CLUSTER_COLORS.get(cid, "#1D3557")
            pct = k["count"] * 100.0 / total_records
            with col_ui:
                st.markdown(
                    f"""
                    <div class="kpi-card" style="border-top-color: {color};">
                        <div class="kpi-badge" style="color: {color};">CỤM {cid} • {pct:.1f}%</div>
                        <div class="kpi-title">{k['segment_name']}</div>
                        <div class="kpi-value">{k['count']} máy</div>
                        <div class="kpi-sub">
                            💰 Giá TB: <b>{k['avg_price_vnd']/1e6:,.2f} tr</b><br>
                            🧠 RAM / ROM: <b>{k['avg_ram_gb']:.1f} GB / {k['avg_storage_gb']:.0f} GB</b><br>
                            🔋 Pin / Cam: <b>{k['avg_battery_mah']:,.0f} mAh / {k['avg_camera_mp']:.0f} MP</b>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.markdown("#### Bảng tổng hợp chi tiết 4 cụm")
        summary_rows = []
        for cl in clusters_meta:
            sm = cl["stats_mongo"]
            top_b = ", ".join(f"{b['brand']} ({b['count']})" for b in cl["top_brands"])
            rep = cl["representative_phone"]
            summary_rows.append(
                {
                    "Cụm": cl["cluster_id"],
                    "Phân khúc": cl["segment_name"],
                    "Số mẫu": cl["count"],
                    "Tỷ lệ (%)": cl["share_pct"],
                    "Giá TB (VNĐ)": f"{sm['avg_price_vnd']:,.0f}",
                    "Khoảng giá (triệu)": f"{sm['min_price_vnd']/1e6:.2f} – {sm['max_price_vnd']/1e6:.2f}",
                    "RAM TB (GB)": sm["avg_ram_gb"],
                    "ROM TB (GB)": sm["avg_storage_gb"],
                    "Pin TB (mAh)": int(sm["avg_battery_mah"]),
                    "Camera TB (MP)": sm["avg_camera_mp"],
                    "Top 3 hãng": top_b,
                    "Mẫu đại diện gần tâm": f"{rep['brand']} {rep['model']}",
                }
            )
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

        st.markdown("#### Biểu đồ phân cụm tương tác")
        c_sel1, c_sel2 = st.columns(2)
        with c_sel1:
            x_label = st.selectbox("Trục X", list(AXIS_OPTIONS.keys()), index=0)
        with c_sel2:
            y_label = st.selectbox("Trục Y", list(AXIS_OPTIONS.keys()), index=1)

        x_col, x_meta_key, x_scale = AXIS_OPTIONS[x_label]
        y_col, y_meta_key, y_scale = AXIS_OPTIONS[y_label]

        cent_rows = []
        for cl in clusters_meta:
            cent_rows.append(
                {
                    "cluster_label": label_map[cl["cluster_id"]],
                    "title": f"Tâm cụm {cl['cluster_id']}: {cl['segment_name']}",
                    x_col: cl["centroid_original"][x_meta_key] * x_scale,
                    y_col: cl["centroid_original"][y_meta_key] * y_scale,
                    "count": cl["count"],
                }
            )
        df_cent = pd.DataFrame(cent_rows)

        points_chart = (
            alt.Chart(df_all)
            .mark_circle(size=58, opacity=0.72, stroke="white", strokeWidth=0.5)
            .encode(
                x=alt.X(f"{x_col}:Q", title=x_label),
                y=alt.Y(f"{y_col}:Q", title=y_label),
                color=alt.Color(
                    "cluster_label:N",
                    title="Phân khúc",
                    scale=alt.Scale(domain=color_domain, range=color_range),
                ),
                tooltip=[
                    alt.Tooltip("phone_id:N", title="Mã máy"),
                    alt.Tooltip("brand:N", title="Hãng"),
                    alt.Tooltip("model:N", title="Mẫu máy"),
                    alt.Tooltip("segment_name:N", title="Phân khúc"),
                    alt.Tooltip("price_vnd:Q", title="Giá (VNĐ)", format=",.0f"),
                    alt.Tooltip("ram_gb:Q", title="RAM (GB)"),
                    alt.Tooltip("storage_gb:Q", title="ROM (GB)"),
                    alt.Tooltip("battery_mah:Q", title="Pin (mAh)", format=","),
                    alt.Tooltip("camera_mp:Q", title="Camera (MP)"),
                ],
            )
        )
        centroid_chart = (
            alt.Chart(df_cent)
            .mark_point(shape="diamond", size=240, filled=True, stroke="#111827", strokeWidth=1.8)
            .encode(
                x=alt.X(f"{x_col}:Q"),
                y=alt.Y(f"{y_col}:Q"),
                color=alt.Color(
                    "cluster_label:N",
                    scale=alt.Scale(domain=color_domain, range=color_range),
                    legend=None,
                ),
                tooltip=[
                    alt.Tooltip("title:N", title="Tâm cụm"),
                    alt.Tooltip("count:Q", title="Số mẫu"),
                    alt.Tooltip(f"{x_col}:Q", title=x_label, format=",.2f"),
                    alt.Tooltip(f"{y_col}:Q", title=y_label, format=",.2f"),
                ],
            )
        )
        st.altair_chart(
            (points_chart + centroid_chart).properties(height=420).interactive(),
            use_container_width=True,
        )
        st.caption("Mẹo: Di chuột lên từng chấm để xem thông số chi tiết; hình thoi viền đen biểu thị 4 tâm cụm (Centroid).")

        ch_left, ch_right = st.columns(2)
        with ch_left:
            st.markdown("#### Đường hội tụ SSE qua 20 vòng lặp")
            hist_df = pd.DataFrame(meta.get("history", []))
            if not hist_df.empty:
                sse_chart = (
                    alt.Chart(hist_df)
                    .mark_line(point=alt.OverlayMarkDef(size=55, color="#1D3557"), color="#1D3557", strokeWidth=2.5)
                    .encode(
                        x=alt.X("iteration:Q", title="Vòng lặp MapReduce", axis=alt.Axis(tickMinStep=1)),
                        y=alt.Y("sse:Q", title="SSE", scale=alt.Scale(zero=False)),
                        tooltip=[
                            alt.Tooltip("iteration:Q", title="Vòng lặp"),
                            alt.Tooltip("sse:Q", title="SSE", format=".6f"),
                            alt.Tooltip("max_shift:Q", title="Độ dịch chuyển max", format=".6f"),
                        ],
                    )
                    .properties(height=300)
                )
                st.altair_chart(sse_chart, use_container_width=True)
        with ch_right:
            st.markdown("#### Top 8 hãng theo phân khúc")
            top_brands = df_all["brand"].value_counts().head(8).index.tolist()
            df_top_b = df_all[df_all["brand"].isin(top_brands)]
            brand_chart = (
                alt.Chart(df_top_b)
                .mark_bar()
                .encode(
                    x=alt.X("brand:N", title="Hãng điện thoại", sort=top_brands),
                    y=alt.Y("count():Q", title="Số lượng mẫu"),
                    color=alt.Color(
                        "cluster_label:N",
                        title="Phân khúc",
                        scale=alt.Scale(domain=color_domain, range=color_range),
                    ),
                    tooltip=[
                        alt.Tooltip("brand:N", title="Hãng"),
                        alt.Tooltip("segment_name:N", title="Phân khúc"),
                        alt.Tooltip("count():Q", title="Số lượng"),
                    ],
                )
                .properties(height=300)
            )
            st.altair_chart(brand_chart, use_container_width=True)

    # ------------------------------------------------------------------
    # TAB 2: TRA CỨU DỮ LIỆU MONGODB
    # ------------------------------------------------------------------
    with tab2:
        st.subheader("Tra cứu & lọc trực tiếp trên MongoDB (`bigdata_phones.smartphones`)")

        all_segments = [c["segment_name"] for c in clusters_meta]
        all_brands = sorted(col.distinct("brand"))
        price_min_mil = float(np.floor(df_all["price_mil"].min()))
        price_max_mil = float(np.ceil(df_all["price_mil"].max()))

        f1, f2, f3 = st.columns([1.2, 1.2, 1.4])
        with f1:
            selected_segments = st.multiselect("Phân khúc", all_segments, default=all_segments)
        with f2:
            selected_brands = st.multiselect("Hãng điện thoại", all_brands, placeholder="Tất cả hãng")
        with f3:
            search_text = st.text_input("Tìm theo tên máy hoặc mã SP", placeholder="Ví dụ: iPhone 14, S23, Redmi, SP0001...")

        price_range = st.slider(
            "Khoảng giá (triệu VNĐ)",
            min_value=price_min_mil,
            max_value=price_max_mil,
            value=(price_min_mil, price_max_mil),
            step=0.5,
        )

        # Build live MongoDB query
        mongo_query: dict = {
            "price_vnd": {
                "$gte": int(price_range[0] * 1_000_000),
                "$lte": int(price_range[1] * 1_000_000),
            }
        }
        if selected_segments:
            mongo_query["segment_name"] = {"$in": selected_segments}
        else:
            mongo_query["segment_name"] = {"$in": []}
        if selected_brands:
            mongo_query["brand"] = {"$in": selected_brands}
        if search_text.strip():
            escaped = search_text.strip()
            mongo_query["$or"] = [
                {"model": {"$regex": escaped, "$options": "i"}},
                {"phone_id": {"$regex": escaped, "$options": "i"}},
                {"brand": {"$regex": escaped, "$options": "i"}},
            ]

        filtered_docs = list(col.find(mongo_query, {"_id": 0}).sort("price_vnd", ASCENDING))
        df_filtered = docs_to_dataframe(filtered_docs)

        m1, m2, m3 = st.columns(3)
        m1.metric("Số kết quả khớp", f"{len(df_filtered)} / {total_records}")
        if not df_filtered.empty:
            m2.metric("Giá trung bình", f"{df_filtered['price_vnd'].mean():,.0f} VNĐ")
            m3.metric("RAM trung bình", f"{df_filtered['ram_gb'].mean():.1f} GB")

            display_df = df_filtered[
                [
                    "phone_id",
                    "brand",
                    "model",
                    "segment_name",
                    "price_vnd",
                    "ram_gb",
                    "storage_gb",
                    "battery_mah",
                    "camera_mp",
                    "screen_inch",
                    "os",
                    "features",
                    "dist_to_centroid",
                ]
            ].rename(
                columns={
                    "phone_id": "Mã SP",
                    "brand": "Hãng",
                    "model": "Tên máy",
                    "segment_name": "Phân khúc",
                    "price_vnd": "Giá (VNĐ)",
                    "ram_gb": "RAM (GB)",
                    "storage_gb": "ROM (GB)",
                    "battery_mah": "Pin (mAh)",
                    "camera_mp": "Camera (MP)",
                    "screen_inch": "Màn hình (\")",
                    "os": "HĐH",
                    "features": "Tính năng",
                    "dist_to_centroid": "KC tới tâm",
                }
            )
            st.dataframe(display_df, use_container_width=True, hide_index=True, height=440)

            csv_bytes = display_df.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label="⬇️ Tải kết quả lọc ra file CSV (mở được bằng Excel)",
                data=csv_bytes,
                file_name="dien_thoai_loc_phan_cum.csv",
                mime="text/csv",
            )
        else:
            st.info("Không tìm thấy mẫu điện thoại nào phù hợp với bộ lọc hiện tại.")

    # ------------------------------------------------------------------
    # TAB 3: DỰ ĐOÁN PHÂN KHÚC MÁY MỚI
    # ------------------------------------------------------------------
    with tab3:
        st.subheader("Dự đoán phân khúc cho một mẫu điện thoại mới")
        st.write(
            "Nhập thông số 5 đặc trưng của máy cần dự đoán. Hệ thống sẽ chuẩn hóa theo "
            "`data/scaler_params.json` và tính **khoảng cách Euclid** tới 4 tâm cụm lưu trong MongoDB (`cluster_metadata`)."
        )

        with st.form("predict_form"):
            in1, in2, in3, in4, in5 = st.columns(5)
            with in1:
                in_price = st.number_input("Giá bán (VNĐ)", min_value=500_000, max_value=100_000_000, value=9_500_000, step=500_000)
            with in2:
                in_ram = st.number_input("RAM (GB)", min_value=1, max_value=32, value=8, step=1)
            with in3:
                in_storage = st.selectbox("Bộ nhớ trong (GB)", [16, 32, 64, 128, 256, 512, 1024], index=4)
            with in4:
                in_battery = st.number_input("Pin (mAh)", min_value=1500, max_value=10000, value=5000, step=100)
            with in5:
                in_camera = st.number_input("Camera chính (MP)", min_value=2.0, max_value=300.0, value=50.0, step=2.0)

            submitted = st.form_submit_button("🚀 Dự đoán phân khúc ngay", type="primary")

        if submitted or "last_prediction" not in st.session_state:
            raw_input = {
                "price_vnd": in_price,
                "ram_gb": in_ram,
                "storage_gb": in_storage,
                "battery_mah": in_battery,
                "camera_mp": in_camera,
            }
            st.session_state["last_prediction"] = raw_input

        raw_input = st.session_state["last_prediction"]
        features = scaler["features"]

        out_of_range = []
        for f in features:
            v = float(raw_input[f])
            if v < scaler["min"][f] or v > scaler["max"][f]:
                out_of_range.append(f"{f} ({v:,.0f} ngoài [{scaler['min'][f]:,.0f}, {scaler['max'][f]:,.0f}])")
        if out_of_range:
            st.warning("Lưu ý: một số thông số nằm ngoài khoảng dữ liệu huấn luyện: " + ", ".join(out_of_range))

        vec_new = normalize_input(raw_input, scaler)

        dist_rows = []
        for cl in clusters_meta:
            cid = cl["cluster_id"]
            c_vec = np.array([float(cl["centroid_norm"][f]) for f in features], dtype=np.float64)
            dist = float(np.linalg.norm(vec_new - c_vec))
            dist_rows.append(
                {
                    "cluster_id": cid,
                    "Phân khúc": f"Cụm {cid}: {cl['segment_name']}",
                    "segment_name": cl["segment_name"],
                    "Khoảng cách Euclid": round(dist, 6),
                    "Giá TB cụm (VNĐ)": f"{cl['stats_mongo']['avg_price_vnd']:,.0f}",
                }
            )
        dist_rows.sort(key=lambda r: r["Khoảng cách Euclid"])
        best = dist_rows[0]
        best_color = CLUSTER_COLORS.get(best["cluster_id"], "#1D3557")

        st.markdown(
            f"""
            <div class="pred-banner" style="background: {best_color};">
                <div style="font-size: 0.85rem; text-transform: uppercase; opacity: 0.92; font-weight: 700;">
                    Kết quả dự đoán phân khúc
                </div>
                <div style="font-size: 1.7rem; font-weight: 800; margin: 0.25rem 0;">
                    Cụm {best['cluster_id']}: {best['segment_name']}
                </div>
                <div style="font-size: 0.95rem; opacity: 0.95;">
                    Khoảng cách Euclid tới tâm cụm gần nhất: <b>{best['Khoảng cách Euclid']:.4f}</b>
                    &nbsp;|&nbsp; Thông số nhập: {raw_input['price_vnd']:,.0f} VNĐ • {raw_input['ram_gb']} GB RAM •
                    {raw_input['storage_gb']} GB ROM • {raw_input['battery_mah']:,} mAh • {raw_input['camera_mp']:.0f} MP
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        p_left, p_right = st.columns([1.05, 1.0])
        with p_left:
            st.markdown("#### Khoảng cách tới cả 4 tâm cụm")
            df_dist = pd.DataFrame(dist_rows).sort_values("cluster_id")
            st.dataframe(
                df_dist[["Phân khúc", "Khoảng cách Euclid", "Giá TB cụm (VNĐ)"]],
                use_container_width=True,
                hide_index=True,
            )
        with p_right:
            st.markdown("#### So sánh trực quan khoảng cách (càng ngắn càng gần)")
            dist_chart = (
                alt.Chart(df_dist)
                .mark_bar(cornerRadiusEnd=6)
                .encode(
                    x=alt.X("Khoảng cách Euclid:Q", title="Khoảng cách Euclid"),
                    y=alt.Y("Phân khúc:N", sort="x", title=""),
                    color=alt.Color(
                        "Phân khúc:N",
                        scale=alt.Scale(domain=color_domain, range=color_range),
                        legend=None,
                    ),
                    tooltip=["Phân khúc:N", alt.Tooltip("Khoảng cách Euclid:Q", format=".6f")],
                )
                .properties(height=180)
            )
            st.altair_chart(dist_chart, use_container_width=True)

        # Find Top 5 nearest phones in MongoDB
        st.markdown("#### Top 5 điện thoại tương tự nhất trong MongoDB")
        mins = np.array([float(scaler["min"][f]) for f in features], dtype=np.float64)
        maxs = np.array([float(scaler["max"][f]) for f in features], dtype=np.float64)
        X_all = np.column_stack(
            [
                df_all["price_vnd"].to_numpy(),
                df_all["ram_gb"].to_numpy(),
                df_all["storage_gb"].to_numpy(),
                df_all["battery_mah"].to_numpy(),
                df_all["camera_mp"].to_numpy(),
            ]
        )
        X_all_norm = (X_all - mins) / (maxs - mins)
        dists_all = np.linalg.norm(X_all_norm - vec_new, axis=1)
        top5_idx = np.argsort(dists_all)[:5]

        df_sim = df_all.iloc[top5_idx].copy()
        df_sim["dist_to_input"] = np.round(dists_all[top5_idx], 4)
        sim_display = df_sim[
            [
                "phone_id",
                "brand",
                "model",
                "segment_name",
                "price_vnd",
                "ram_gb",
                "storage_gb",
                "battery_mah",
                "camera_mp",
                "dist_to_input",
            ]
        ].rename(
            columns={
                "phone_id": "Mã SP",
                "brand": "Hãng",
                "model": "Tên máy",
                "segment_name": "Phân khúc",
                "price_vnd": "Giá (VNĐ)",
                "ram_gb": "RAM (GB)",
                "storage_gb": "ROM (GB)",
                "battery_mah": "Pin (mAh)",
                "camera_mp": "Camera (MP)",
                "dist_to_input": "Độ lệch Euclid",
            }
        )
        st.dataframe(sim_display, use_container_width=True, hide_index=True)

    # ------------------------------------------------------------------
    # TAB 4: KIẾN TRÚC & THÔNG SỐ CHẠY HADOOP
    # ------------------------------------------------------------------
    with tab4:
        st.subheader("Thông số phiên chạy Hadoop MapReduce (`cluster_metadata`)")

        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Số cụm (K)", meta["k"])
        s2.metric("Số vòng lặp hội tụ", meta["iterations_run"])
        s3.metric("Final SSE", f"{meta['final_sse']:.6f}")
        s4.metric("Silhouette Score", f"{meta['silhouette_score']:.4f}")

        st.markdown("#### Sơ đồ kiến trúc Pipeline Big Data")
        st.markdown(
            """
            <div class="flow-container">
                <div class="flow-box">
                    <div class="flow-title">1. Dataset CSV</div>
                    <div class="flow-desc">980 dòng gốc<br>Làm sạch → 954 mẫu</div>
                </div>
                <div class="flow-arrow">➜</div>
                <div class="flow-box mongo">
                    <div class="flow-title">2. MongoDB</div>
                    <div class="flow-desc"><code>bigdata_phones</code><br><code>.smartphones</code></div>
                </div>
                <div class="flow-arrow">➜</div>
                <div class="flow-box highlight">
                    <div class="flow-title">3. Chuẩn hóa &amp; HDFS</div>
                    <div class="flow-desc">Min-Max [0, 1]<br><code>/phone-input</code></div>
                </div>
                <div class="flow-arrow">➜</div>
                <div class="flow-box hadoop">
                    <div class="flow-title">4. MapReduce K-Means</div>
                    <div class="flow-desc">Java 11 (JAR)<br><code>/phone-kmeans</code></div>
                </div>
                <div class="flow-arrow">➜</div>
                <div class="flow-box mongo">
                    <div class="flow-title">5. Cập nhật MongoDB</div>
                    <div class="flow-desc"><code>cluster_id</code>, <code>segment</code><br>+ <code>cluster_metadata</code></div>
                </div>
                <div class="flow-arrow">➜</div>
                <div class="flow-box highlight">
                    <div class="flow-title">6. Trực quan hóa</div>
                    <div class="flow-desc">5 biểu đồ 300 DPI<br>+ Web Streamlit</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("#### Thông tin chi tiết phiên chạy")
        info_df = pd.DataFrame(
            [
                {"Thuộc tính": "Thuật toán", "Giá trị": meta.get("algorithm")},
                {"Thuộc tính": "Tổng bản ghi huấn luyện", "Giá trị": str(meta.get("num_records"))},
                {"Thuộc tính": "5 đặc trưng số", "Giá trị": ", ".join(meta.get("features", []))},
                {"Thuộc tính": "Thời điểm cập nhật (UTC)", "Giá trị": meta.get("updated_at")},
                {"Thuộc tính": "HDFS Centroids", "Giá trị": meta["hdfs_sources"]["centroids"]},
                {"Thuộc tính": "HDFS History CSV", "Giá trị": meta["hdfs_sources"]["history"]},
                {"Thuộc tính": "HDFS Assignments", "Giá trị": meta["hdfs_sources"]["assignments"]},
            ]
        )
        st.dataframe(info_df, use_container_width=True, hide_index=True)

        st.markdown("#### Tâm cụm chuẩn hóa vs Giá trị gốc")
        cent_compare = []
        for cl in clusters_meta:
            cn = cl["centroid_norm"]
            co = cl["centroid_original"]
            cent_compare.append(
                {
                    "Cụm": cl["cluster_id"],
                    "Phân khúc": cl["segment_name"],
                    "price (norm)": cn["price_vnd"],
                    "ram (norm)": cn["ram_gb"],
                    "rom (norm)": cn["storage_gb"],
                    "bat (norm)": cn["battery_mah"],
                    "cam (norm)": cn["camera_mp"],
                    "Giá gốc (VNĐ)": f"{co['price_vnd']:,.0f}",
                    "RAM (GB)": co["ram_gb"],
                    "ROM (GB)": co["storage_gb"],
                    "Pin (mAh)": int(round(co["battery_mah"])),
                    "Cam (MP)": co["camera_mp"],
                }
            )
        st.dataframe(pd.DataFrame(cent_compare), use_container_width=True, hide_index=True)

        with st.expander("🖼️ Xem nhanh 5 biểu đồ PNG (300 DPI) dùng cho Báo cáo & Slide"):
            chart_files = [
                ("1. Phương pháp Elbow (K = 2..8)", CHARTS_DIR / "1_elbow_method.png"),
                ("2. Đường hội tụ SSE qua 20 vòng lặp", CHARTS_DIR / "2_sse_convergence.png"),
                ("3. Phân tán Giá bán vs RAM", CHARTS_DIR / "3_scatter_price_ram.png"),
                ("4. Phân tán Giá bán vs Camera", CHARTS_DIR / "4_scatter_price_camera.png"),
                ("5. Phân bố quy mô & Top 8 hãng theo phân khúc", CHARTS_DIR / "5_brand_distribution.png"),
            ]
            for caption, path in chart_files:
                if path.exists():
                    st.image(str(path), caption=caption, use_container_width=True)
                else:
                    st.info(f"Chưa có file `{path.name}`. Chạy `scripts/4_export_charts.py` để tạo.")


if __name__ == "__main__":
    main()
