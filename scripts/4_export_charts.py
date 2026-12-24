import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter
from pymongo import ASCENDING, MongoClient
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CHARTS_DIR = BASE_DIR / "charts"
NORMALIZED_PATH = DATA_DIR / "phones_normalized.txt"
HISTORY_CSV_PATH = DATA_DIR / "kmeans_history.csv"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"
COLLECTION_NAME = "smartphones"
META_COLLECTION_NAME = "cluster_metadata"

# Consistent palette for 4 clusters (sorted by price ascending)
CLUSTER_COLORS = {
    0: "#2E86AB",  # Phổ thông - Giá rẻ (blue)
    1: "#2A9D8F",  # Tầm trung - Đa năng (teal)
    2: "#F4A261",  # Cận cao cấp - Hiệu năng cao (amber/orange)
    3: "#E63946",  # Cao cấp - Flagship (crimson red)
}


def configure_matplotlib() -> None:
    plt.style.use("seaborn-v0_8-whitegrid")
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Segoe UI", "Arial", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "axes.titlesize": 14,
            "axes.titleweight": "bold",
            "axes.labelsize": 11.5,
            "axes.labelweight": "bold",
            "legend.fontsize": 9.5,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "figure.facecolor": "white",
            "axes.facecolor": "#FAFBFD",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
        }
    )


def load_data_from_mongo() -> tuple[pd.DataFrame, dict]:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    try:
        client.admin.command("ping")
        db = client[DB_NAME]
        docs = list(
            db[COLLECTION_NAME].find({}, {"_id": 0}).sort("phone_id", ASCENDING)
        )
        meta = db[META_COLLECTION_NAME].find_one({"_id": "latest_kmeans_run"})
    finally:
        client.close()

    if not docs or meta is None:
        raise RuntimeError(
            "Thiếu dữ liệu trong MongoDB! Hãy chạy scripts/1_import_to_mongo.py và 3_hdfs_to_mongo.py trước."
        )

    rows = []
    for d in docs:
        specs = d.get("specs") or {}
        rows.append(
            {
                "phone_id": d["phone_id"],
                "brand": d["brand"],
                "model": d["model"],
                "price_vnd": float(d["price_vnd"]),
                "price_mil": float(d["price_vnd"]) / 1_000_000.0,
                "ram_gb": float(specs.get("ram_gb", 0)),
                "storage_gb": float(specs.get("storage_gb", 0)),
                "battery_mah": float(specs.get("battery_mah", 0)),
                "camera_mp": float(specs.get("camera_mp", 0)),
                "screen_inch": float(specs.get("screen_inch", 0)),
                "os": d.get("os", "Other"),
                "cluster_id": int(d["cluster_id"]),
                "segment_name": d["segment_name"],
            }
        )
    return pd.DataFrame(rows), meta


def plot_1_elbow_method(X: np.ndarray, chosen_k: int, out_path: Path) -> None:
    ks = list(range(2, 9))
    sses = []
    sils = []
    for k in ks:
        km = KMeans(n_clusters=k, random_state=42, n_init=20).fit(X)
        sses.append(float(km.inertia_))
        sils.append(float(silhouette_score(X, km.labels_)))

    fig, ax1 = plt.subplots(figsize=(9.6, 5.6))

    color_sse = "#1D3557"
    color_sil = "#E63946"

    line1 = ax1.plot(
        ks,
        sses,
        marker="o",
        markersize=8,
        linewidth=2.5,
        color=color_sse,
        label="SSE (Tổng bình phương sai số)",
    )
    ax1.set_xlabel("Số cụm K")
    ax1.set_ylabel("SSE (không gian chuẩn hóa [0, 1])", color=color_sse)
    ax1.tick_params(axis="y", labelcolor=color_sse)
    ax1.set_xticks(ks)

    for k, s in zip(ks, sses):
        ax1.annotate(
            f"{s:.1f}",
            (k, s),
            textcoords="offset points",
            xytext=(0, 9),
            ha="center",
            fontsize=8.8,
            color=color_sse,
            fontweight="bold" if k == chosen_k else "normal",
        )

    ax1.axvline(chosen_k, color="#2A9D8F", linestyle="--", linewidth=2.0, alpha=0.85)
    idx_chosen = ks.index(chosen_k)
    ax1.scatter(
        [chosen_k],
        [sses[idx_chosen]],
        s=210,
        facecolor="#2A9D8F",
        edgecolor="white",
        linewidth=2,
        zorder=5,
    )
    ax1.annotate(
        f"Chọn K = {chosen_k}\n(Điểm gập Elbow\n& phân khúc rõ nghĩa)",
        xy=(chosen_k, sses[idx_chosen]),
        xytext=(chosen_k + 0.55, sses[idx_chosen] + 15),
        fontsize=9.5,
        fontweight="bold",
        color="#1B4332",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#E9F5EE", edgecolor="#2A9D8F", lw=1.2),
        arrowprops=dict(arrowstyle="->", color="#2A9D8F", lw=1.6),
    )

    ax2 = ax1.twinx()
    line2 = ax2.plot(
        ks,
        sils,
        marker="s",
        markersize=7,
        linewidth=2.0,
        linestyle="--",
        color=color_sil,
        label="Silhouette Score (thang đo phụ)",
    )
    ax2.set_ylabel("Silhouette Score", color=color_sil)
    ax2.tick_params(axis="y", labelcolor=color_sil)
    ax2.set_ylim(0.26, 0.42)
    ax2.grid(False)

    lines = line1 + line2
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc="upper right", frameon=True, facecolor="white", edgecolor="#D0D7DE")

    fig.suptitle(
        "Phương pháp Elbow & Silhouette Score để chọn số cụm tối ưu (K = 2..8)",
        fontsize=14.5,
        fontweight="bold",
        y=0.98,
    )
    ax1.set_title(
        "Dữ liệu: 954 mẫu điện thoại sau chuẩn hóa Min-Max 5 đặc trưng (Giá, RAM, ROM, Pin, Camera)",
        fontsize=10.5,
        fontweight="normal",
        color="#4A5568",
        pad=10,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_2_sse_convergence(history_df: pd.DataFrame, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9.6, 5.4))

    iters = history_df["iteration"].to_numpy()
    sses = history_df["sse"].to_numpy()

    ax.plot(iters, sses, marker="o", markersize=7, linewidth=2.6, color="#1D3557", zorder=4)
    ax.fill_between(iters, sses, sses.min() - 2, color="#457B9D", alpha=0.12)

    # Key annotations
    ax.annotate(
        f"Vòng 1\nSSE = {sses[0]:.2f}",
        xy=(iters[0], sses[0]),
        xytext=(iters[0] + 1.4, sses[0] - 4.0),
        fontsize=9.5,
        fontweight="bold",
        color="#1D3557",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#EDF2F7", edgecolor="#457B9D"),
        arrowprops=dict(arrowstyle="->", color="#457B9D", lw=1.4),
    )
    if len(iters) >= 2:
        ax.annotate(
            f"Vòng 2 (giảm mạnh)\nSSE = {sses[1]:.2f}",
            xy=(iters[1], sses[1]),
            xytext=(iters[1] + 2.2, sses[1] + 13.0),
            fontsize=9.5,
            color="#2A9D8F",
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#E9F5EE", edgecolor="#2A9D8F"),
            arrowprops=dict(arrowstyle="->", color="#2A9D8F", lw=1.4),
        )
    ax.scatter([iters[-1]], [sses[-1]], s=150, color="#E63946", edgecolor="white", linewidth=1.8, zorder=5)
    ax.annotate(
        f"Hội tụ (Vòng {int(iters[-1])})\nSSE = {sses[-1]:.2f}\nmax_shift = {history_df['max_shift'].iloc[-1]:.6f}",
        xy=(iters[-1], sses[-1]),
        xytext=(iters[-1] - 5.2, sses[-1] + 14.0),
        fontsize=9.5,
        fontweight="bold",
        color="#9B2226",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#FFF1F2", edgecolor="#E63946"),
        arrowprops=dict(arrowstyle="->", color="#E63946", lw=1.4),
    )

    ax.set_xticks(iters)
    ax.set_xlabel("Vòng lặp MapReduce (Iteration)")
    ax.set_ylabel("SSE (Tổng bình phương khoảng cách tới tâm cụm)")
    ax.set_ylim(sses.min() - 4, sses.max() + 8)
    fig.suptitle(
        "Quá trình hội tụ SSE của Hadoop MapReduce K-Means (Java 11, K = 4)",
        fontsize=14.5,
        fontweight="bold",
        y=0.98,
    )
    ax.set_title(
        "Nguồn: HDFS /phone-kmeans/history.csv — Khởi tạo K-Means++ (seed = 42), ngưỡng dừng ε = 0.0001",
        fontsize=10.5,
        fontweight="normal",
        color="#4A5568",
        pad=10,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_scatter_with_centroids(
    df: pd.DataFrame,
    meta: dict,
    x_col: str,
    y_col: str,
    x_label: str,
    y_label: str,
    title: str,
    subtitle: str,
    cent_x_key: str,
    cent_y_key: str,
    x_scale: float,
    out_path: Path,
    centroid_offsets: dict[int, tuple[int, int]],
) -> None:
    fig, ax = plt.subplots(figsize=(10.0, 6.0))

    clusters_meta = sorted(meta["clusters"], key=lambda c: c["cluster_id"])
    for cl in clusters_meta:
        cid = cl["cluster_id"]
        sub = df[df["cluster_id"] == cid]
        ax.scatter(
            sub[x_col],
            sub[y_col],
            s=48,
            alpha=0.68,
            color=CLUSTER_COLORS.get(cid, "#6C757D"),
            edgecolor="white",
            linewidth=0.45,
            label=f"Cụm {cid}: {cl['segment_name']} (n={cl['count']})",
            zorder=3,
        )

    for cl in clusters_meta:
        cid = cl["cluster_id"]
        cx = cl["centroid_original"][cent_x_key] * x_scale
        cy = cl["centroid_original"][cent_y_key]
        ax.scatter(
            [cx],
            [cy],
            marker="*",
            s=420,
            color=CLUSTER_COLORS.get(cid, "#000000"),
            edgecolor="#111827",
            linewidth=1.4,
            zorder=6,
        )
        dx, dy = centroid_offsets.get(cid, (8, 8))
        ax.annotate(
            f"Tâm {cid}",
            xy=(cx, cy),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=9.2,
            fontweight="bold",
            color="#111827",
            bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#374151", alpha=0.92, lw=0.9),
            zorder=7,
        )

    # Invisible handle for centroid marker explanation
    ax.scatter(
        [],
        [],
        marker="*",
        s=220,
        color="#FFFFFF",
        edgecolor="#111827",
        linewidth=1.3,
        label="Tâm cụm (Centroid)",
    )

    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#D0D7DE", borderpad=0.65)
    fig.suptitle(title, fontsize=14.5, fontweight="bold", y=0.98)
    ax.set_title(subtitle, fontsize=10.5, fontweight="normal", color="#4A5568", pad=10)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_5_brand_distribution(df: pd.DataFrame, meta: dict, out_path: Path) -> None:
    fig, (ax_left, ax_right) = plt.subplots(
        1, 2, figsize=(13.2, 5.8), gridspec_kw={"width_ratios": [1.0, 1.45]}
    )

    clusters_meta = sorted(meta["clusters"], key=lambda c: c["cluster_id"])
    total = len(df)

    # Left panel: horizontal bar of cluster counts & shares
    labels_left = [f"Cụm {c['cluster_id']}\n{c['segment_name']}" for c in clusters_meta]
    counts_left = [c["count"] for c in clusters_meta]
    colors_left = [CLUSTER_COLORS.get(c["cluster_id"], "#6C757D") for c in clusters_meta]

    y_pos = np.arange(len(clusters_meta))
    bars = ax_left.barh(y_pos, counts_left, color=colors_left, edgecolor="white", height=0.6)
    ax_left.set_yticks(y_pos)
    ax_left.set_yticklabels(labels_left, fontsize=9.8, fontweight="bold")
    ax_left.invert_yaxis()
    ax_left.set_xlabel("Số lượng mẫu điện thoại")
    ax_left.set_xlim(0, max(counts_left) * 1.28)
    ax_left.set_title("Quy mô từng phân khúc", fontsize=12.5, fontweight="bold", pad=10)

    for bar, cnt in zip(bars, counts_left):
        pct = cnt * 100.0 / total
        ax_left.text(
            bar.get_width() + 10,
            bar.get_y() + bar.get_height() / 2,
            f"{cnt} mẫu ({pct:.1f}%)",
            va="center",
            fontsize=9.5,
            fontweight="bold",
            color="#1F2937",
        )

    # Right panel: stacked bar of top 8 brands across 4 clusters
    top_brands = df["brand"].value_counts().head(8).index.tolist()
    pivot = (
        df[df["brand"].isin(top_brands)]
        .groupby(["brand", "cluster_id"])
        .size()
        .unstack(fill_value=0)
        .reindex(top_brands)
    )
    for cid in [0, 1, 2, 3]:
        if cid not in pivot.columns:
            pivot[cid] = 0
    pivot = pivot[[0, 1, 2, 3]]

    bottom = np.zeros(len(top_brands))
    x_idx = np.arange(len(top_brands))
    for cl in clusters_meta:
        cid = cl["cluster_id"]
        vals = pivot[cid].to_numpy()
        ax_right.bar(
            x_idx,
            vals,
            bottom=bottom,
            color=CLUSTER_COLORS.get(cid, "#6C757D"),
            edgecolor="white",
            linewidth=0.6,
            label=f"Cụm {cid}: {cl['segment_name']}",
            width=0.66,
        )
        for xi, v, b in zip(x_idx, vals, bottom):
            if v >= 12:
                ax_right.text(
                    xi,
                    b + v / 2,
                    str(int(v)),
                    ha="center",
                    va="center",
                    fontsize=8.2,
                    color="white",
                    fontweight="bold",
                )
        bottom += vals

    for xi, tot in zip(x_idx, bottom):
        ax_right.text(
            xi,
            tot + 2.5,
            str(int(tot)),
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
            color="#1F2937",
        )

    ax_right.set_xticks(x_idx)
    ax_right.set_xticklabels(top_brands, rotation=18, ha="right", fontsize=10, fontweight="bold")
    ax_right.set_ylabel("Số lượng mẫu")
    ax_right.set_ylim(0, bottom.max() * 1.16)
    ax_right.set_title("Top 8 hãng điện thoại theo 4 phân khúc", fontsize=12.5, fontweight="bold", pad=10)
    ax_right.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#D0D7DE", fontsize=8.8)

    fig.suptitle(
        "Phân bố số lượng điện thoại và Top hãng theo từng phân khúc (Tổng: 954 mẫu)",
        fontsize=14.5,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    configure_matplotlib()
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    df, meta = load_data_from_mongo()
    X = np.loadtxt(NORMALIZED_PATH, delimiter=",", dtype=np.float64)
    history_df = pd.read_csv(HISTORY_CSV_PATH)

    outputs = [
        CHARTS_DIR / "1_elbow_method.png",
        CHARTS_DIR / "2_sse_convergence.png",
        CHARTS_DIR / "3_scatter_price_ram.png",
        CHARTS_DIR / "4_scatter_price_camera.png",
        CHARTS_DIR / "5_brand_distribution.png",
    ]

    plot_1_elbow_method(X, chosen_k=int(meta["k"]), out_path=outputs[0])
    plot_2_sse_convergence(history_df, out_path=outputs[1])
    plot_scatter_with_centroids(
        df=df,
        meta=meta,
        x_col="price_mil",
        y_col="ram_gb",
        x_label="Giá bán (triệu VNĐ)",
        y_label="Dung lượng RAM (GB)",
        title="Phân cụm điện thoại theo Giá bán và Dung lượng RAM (K = 4)",
        subtitle="Kết quả từ Hadoop MapReduce K-Means (Java 11) — 954 mẫu điện thoại",
        cent_x_key="price_vnd",
        cent_y_key="ram_gb",
        x_scale=1e-6,
        out_path=outputs[2],
        centroid_offsets={0: (-46, -24), 1: (12, -20), 2: (12, 10), 3: (10, 12)},
    )
    plot_scatter_with_centroids(
        df=df,
        meta=meta,
        x_col="price_mil",
        y_col="camera_mp",
        x_label="Giá bán (triệu VNĐ)",
        y_label="Camera chính (MP)",
        title="Phân cụm điện thoại theo Giá bán và Camera chính (K = 4)",
        subtitle="Kết quả từ Hadoop MapReduce K-Means (Java 11) — 954 mẫu điện thoại",
        cent_x_key="price_vnd",
        cent_y_key="camera_mp",
        x_scale=1e-6,
        out_path=outputs[3],
        centroid_offsets={0: (-46, -22), 1: (12, 10), 2: (12, 10), 3: (10, -24)},
    )
    plot_5_brand_distribution(df, meta, out_path=outputs[4])

    print("=" * 72)
    print("ĐÃ XUẤT THÀNH CÔNG 5 BIỂU ĐỒ PNG (300 DPI)")
    print("=" * 72)
    for path in outputs:
        print(f" - {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
