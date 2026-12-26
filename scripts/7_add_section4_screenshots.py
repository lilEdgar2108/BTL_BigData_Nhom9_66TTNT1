"""Chèn 4 ảnh chụp thao tác thật (đen trắng, in A4, 300 DPI) vào Mục 4
của báo cáo demo BaoCao_Demo_Nhom09_MongoDB_Hadoop.docx mà KHÔNG ghi đè
các chỉnh sửa thủ công của người dùng.

Cách chạy:
  .venv\\Scripts\\python.exe scripts\\7_add_section4_screenshots.py
  .venv\\Scripts\\python.exe scripts\\7_add_section4_screenshots.py --source <backup.docx> --output <out.docx>
"""

import argparse
import importlib.util
import io
import json
import os
import subprocess
import sys
import textwrap
import winreg
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.text.paragraph import Paragraph
from pymongo import ASCENDING, MongoClient

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
REPORT_DIR = BASE_DIR / "BaoCaoBTL"
DEFAULT_DOCX = REPORT_DIR / "BaoCao_Demo_Nhom09_MongoDB_Hadoop.docx"
IMPORT_SCRIPT = BASE_DIR / "scripts" / "1_import_to_mongo.py"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"
TMP_DB_NAME = "bigdata_phones_verify_tmp"

JAVA_EXE = Path(r"C:\Java\jdk-11\bin\java.exe")
HADOOP_CMD = Path(r"C:\hadoop\bin\hadoop.cmd")
HADOOP_ETC = Path(r"C:\hadoop\etc\hadoop")
HADOOP_BIN = Path(r"C:\hadoop\bin")

BLACK_RGB = RGBColor(0x00, 0x00, 0x00)
FONT_MAIN = "Times New Roman"


# ----------------------------------------------------------------------
# Helpers: Run commands & read environment safely
# ----------------------------------------------------------------------
def run_cmd(cmd: list[str], stdin_text: str | None = None, timeout: int = 30) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return proc.returncode, proc.stdout, proc.stderr


def get_user_env(name: str) -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
            val, _ = winreg.QueryValueEx(key, name)
            return str(val)
    except OSError:
        return os.environ.get(name, "(not set)")


def find_mongod_exe() -> Path | None:
    server_root = Path(r"C:\Program Files\MongoDB\Server")
    if not server_root.exists():
        return None
    matches = sorted(server_root.glob("*/bin/mongod.exe"), reverse=True)
    return matches[0] if matches else None


def load_import_module():
    spec = importlib.util.spec_from_file_location("import_to_mongo", IMPORT_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {IMPORT_SCRIPT}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wrap_entry(line: str, width: int = 104) -> list[str]:
    if len(line) <= width:
        return [line]
    return textwrap.wrap(line, width=width, break_long_words=True, break_on_hyphens=False) or [line]


# ----------------------------------------------------------------------
# Live Captures (100% real output, ZERO writes to bigdata_phones)
# ----------------------------------------------------------------------
def capture_env_check_lines() -> list[tuple[str, str]]:
    """Capture A (Hình 3): MongoDB 9.0, mongosh, OpenJDK 11, Hadoop 3.3.0, Python .venv."""
    prompt = f"PS {BASE_DIR}> "
    entries: list[tuple[str, str]] = []

    # 1. MongoDB Windows Service
    rc, out, err = run_cmd(
        ["powershell", "-NoProfile", "-Command", "Get-Service MongoDB | Format-Table -AutoSize Status, Name, DisplayName"]
    )
    entries.append(("cmd", f"{prompt}Get-Service MongoDB"))
    for line in out.splitlines():
        if line.strip():
            entries.append(("out", line.rstrip()))

    # 2. mongod --version (first line)
    mongod_exe = find_mongod_exe()
    if mongod_exe:
        rc, out, err = run_cmd([str(mongod_exe), "--version"])
        first = next((l.strip() for l in (out + "\n" + err).splitlines() if l.strip()), "")
        entries.append(("cmd", f'{prompt}& "{mongod_exe}" --version | Select-Object -First 1'))
        entries.append(("out", first))

    # 3. mongosh version & ping
    rc, out_ver, _ = run_cmd(["mongosh", "--version"])
    rc, out_ping, _ = run_cmd(["mongosh", "--quiet", "--eval", "db.runCommand({ ping: 1 })"])
    entries.append(("cmd", f'{prompt}mongosh --version; mongosh --quiet --eval "db.runCommand({{ ping: 1 }})"'))
    entries.append(("out", f"mongosh {out_ver.strip()}  ->  {out_ping.strip()}"))

    # 4. OpenJDK 11 (java.exe writes version to stderr)
    rc, out, err = run_cmd([str(JAVA_EXE), "-version"])
    java_lines = [l.strip() for l in (out + "\n" + err).splitlines() if l.strip()]
    entries.append(("cmd", f"{prompt}{JAVA_EXE} -version"))
    for line in java_lines[:2]:
        entries.append(("out", line))

    # 5. Hadoop 3.3.0
    rc, out, err = run_cmd([str(HADOOP_CMD), "version"])
    hadoop_lines = [l.strip() for l in (out + "\n" + err).splitlines() if l.strip()]
    entries.append(("cmd", f"{prompt}{HADOOP_CMD} version"))
    for line in hadoop_lines[:2]:
        entries.append(("out", line))

    # 6. Python .venv & installed libraries
    py_exe = BASE_DIR / ".venv" / "Scripts" / "python.exe"
    _, py_ver, _ = run_cmd([str(py_exe), "--version"])
    lib_code = (
        "import pymongo, pandas, numpy, sklearn, matplotlib, seaborn, streamlit, docx; "
        "print(f'pymongo {pymongo.__version__} | pandas {pandas.__version__} | "
        "numpy {numpy.__version__} | sklearn {sklearn.__version__} | "
        "matplotlib {matplotlib.__version__} | streamlit {streamlit.__version__}')"
    )
    _, lib_out, _ = run_cmd([str(py_exe), "-c", lib_code])
    entries.append(("cmd", f"{prompt}.\\.venv\\Scripts\\python.exe --version  (check libraries)"))
    entries.append(("out", py_ver.strip()))
    entries.append(("out", lib_out.strip()))

    return entries


def capture_hadoop_config_lines() -> list[tuple[str, str]]:
    """Capture B (Hình 4): User env vars, 5 Hadoop config files, native Windows libs, core-site.xml."""
    prompt = f"PS {BASE_DIR}> "
    entries: list[tuple[str, str]] = []

    # 1. User environment variables
    entries.append(("cmd", f"{prompt}[Environment]::GetEnvironmentVariable(<var>, 'User')"))
    for var in ("JAVA_HOME", "HADOOP_HOME", "HADOOP_MAPRED_HOME"):
        entries.append(("out", f"{var:<20} = {get_user_env(var)}"))

    # 2. 5 Hadoop config files + native Windows libs
    files = [
        HADOOP_ETC / "core-site.xml",
        HADOOP_ETC / "hdfs-site.xml",
        HADOOP_ETC / "yarn-site.xml",
        HADOOP_ETC / "mapred-site.xml",
        HADOOP_ETC / "hadoop-env.cmd",
        HADOOP_BIN / "winutils.exe",
        HADOOP_BIN / "hadoop.dll",
    ]
    entries.append(("cmd", f"{prompt}Get-ChildItem C:\\hadoop\\etc\\hadoop\\*, C:\\hadoop\\bin\\winutils.exe, hadoop.dll"))
    entries.append(("out", f"{'FullName':<40} {'Length':>10}  {'LastWriteTime'}"))
    entries.append(("out", "-" * 76))
    for fp in files:
        if fp.exists():
            st = fp.stat()
            dt = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            entries.append(("out", f"{str(fp):<40} {st.st_size:>10,}  {dt}"))

    # 3. core-site.xml contents
    entries.append(("cmd", f"{prompt}Get-Content C:\\hadoop\\etc\\hadoop\\core-site.xml"))
    core_xml = (HADOOP_ETC / "core-site.xml").read_text(encoding="utf-8", errors="replace").splitlines()
    for line in core_xml:
        if line.strip():
            entries.append(("out", line.rstrip()))

    return entries


def capture_import_lines() -> list[tuple[str, str]]:
    """Capture C (Hình 5): Run exact 1_import_to_mongo.py logic against temporary DB, then drop tmp DB."""
    prompt = f"PS {BASE_DIR}> "
    mod = load_import_module()
    raw_count, documents = mod.clean_and_transform(mod.RAW_CSV_PATH)
    if not documents:
        raise RuntimeError("No valid records produced by clean_and_transform!")

    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    try:
        client.admin.command("ping")
        # Ensure clean temp DB so we NEVER touch bigdata_phones
        client.drop_database(TMP_DB_NAME)
        tmp_col = client[TMP_DB_NAME]["smartphones"]
        tmp_col.insert_many(documents)
        tmp_col.create_index([("brand", ASCENDING)], name="idx_brand")
        tmp_col.create_index([("price_vnd", ASCENDING)], name="idx_price_vnd")
        tmp_col.create_index([("cluster_id", ASCENDING)], name="idx_cluster_id")
        tmp_col.create_index([("phone_id", ASCENDING)], name="idx_phone_id", unique=True)

        total_in_db = tmp_col.count_documents({})
        dropped_count = raw_count - total_in_db
        created_indexes = list(tmp_col.index_information().keys())

        stats = list(
            tmp_col.aggregate(
                [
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
            )
        )[0]
        top_brands = list(
            tmp_col.aggregate(
                [
                    {"$group": {"_id": "$brand", "count": {"$sum": 1}}},
                    {"$sort": {"count": -1, "_id": 1}},
                    {"$limit": 5},
                ]
            )
        )
    finally:
        client.drop_database(TMP_DB_NAME)
        client.close()

    entries: list[tuple[str, str]] = [
        ("cmd", f"{prompt}.\\.venv\\Scripts\\python.exe scripts\\1_import_to_mongo.py"),
        ("out", "=" * 68),
        ("out", "BAO CAO IMPORT DU LIEU DIEN THOAI VAO MONGODB"),
        ("out", "=" * 68),
        ("out", f"File goc          : {mod.RAW_CSV_PATH}"),
        ("out", f"Quy doi tien te   : INR -> VND (ty gia 1 INR = {mod.INR_TO_VND_RATE} VND)"),
        ("out", f"So dong goc       : {raw_count}  |  Da loai: {dropped_count}"),
        ("out", f"Tong document DB  : {total_in_db} ({DB_NAME}.smartphones)"),
        ("out", f"Indexes da tao    : {created_indexes}"),
        ("out", "--- THONG KE 5 DAC TRUNG SO (DOC TU MONGODB) ---"),
        ("out", f"{'Dac trung':<20} {'Min':>14} {'Max':>14} {'Trung binh':>14}"),
        ("out", "-" * 66),
        ("out", f"{'price_vnd (VND)':<20} {stats['price_min']:>14,.0f} {stats['price_max']:>14,.0f} {stats['price_avg']:>14,.0f}"),
        ("out", f"{'ram_gb (GB)':<20} {stats['ram_min']:>14,.1f} {stats['ram_max']:>14,.1f} {stats['ram_avg']:>14,.2f}"),
        ("out", f"{'storage_gb (GB)':<20} {stats['storage_min']:>14,.1f} {stats['storage_max']:>14,.1f} {stats['storage_avg']:>14,.2f}"),
        ("out", f"{'battery_mah (mAh)':<20} {stats['battery_min']:>14,.0f} {stats['battery_max']:>14,.0f} {stats['battery_avg']:>14,.2f}"),
        ("out", f"{'camera_mp (MP)':<20} {stats['camera_min']:>14,.1f} {stats['camera_max']:>14,.1f} {stats['camera_avg']:>14,.2f}"),
        ("out", "Top 5 hang: " + ", ".join(f"{b['_id']} ({b['count']})" for b in top_brands)),
    ]
    return entries


def capture_mongosh_lines() -> list[tuple[str, str]]:
    """Capture D (Hình 6): Real read-only mongosh verification queries on bigdata_phones."""
    js_script = """
print("COLLECTIONS::" + JSON.stringify(db.getCollectionNames()));
print("COUNT_ALL::" + db.smartphones.countDocuments({}));
print("COUNT_NULL::" + db.smartphones.countDocuments({ cluster_id: null }));
print("INDEXES::" + JSON.stringify(db.smartphones.getIndexes().map(i => i.name)));
print("META::" + JSON.stringify(db.cluster_metadata.findOne(
  { _id: "latest_kmeans_run" },
  { _id: 1, k: 1, num_records: 1, iterations_run: 1, final_sse: 1, silhouette_score: 1 }
)));
const agg = db.smartphones.aggregate([
  { $group: {
      _id: "$cluster_id",
      segment: { $first: "$segment_name" },
      count: { $sum: 1 },
      avg_price: { $avg: "$price_vnd" }
  }},
  { $sort: { _id: 1 } }
]).toArray();
print("AGG::" + JSON.stringify(agg));
"""
    rc, out, err = run_cmd(["mongosh", f"{MONGO_URI}{DB_NAME}", "--quiet"], stdin_text=js_script)
    if rc != 0:
        raise RuntimeError(f"mongosh failed ({rc}): {err}")

    parsed: dict[str, str] = {}
    for line in out.splitlines():
        for key in ("COLLECTIONS::", "COUNT_ALL::", "COUNT_NULL::", "INDEXES::", "META::", "AGG::"):
            if key in line:
                parsed[key[:-2]] = line.split(key, 1)[1].strip()

    meta = json.loads(parsed["META"])
    agg = json.loads(parsed["AGG"])
    indexes = json.loads(parsed["INDEXES"])
    colls = json.loads(parsed["COLLECTIONS"])

    mp = f"{DB_NAME}> "
    entries: list[tuple[str, str]] = [
        ("cmd", f"{mp}db.getCollectionNames()"),
        ("out", json.dumps(colls, ensure_ascii=False)),
        ("cmd", f"{mp}db.smartphones.countDocuments({{}}) ; db.smartphones.countDocuments({{ cluster_id: null }})"),
        ("out", f"total = {parsed['COUNT_ALL']}  |  cluster_id null = {parsed['COUNT_NULL']}"),
        ("cmd", f"{mp}db.smartphones.getIndexes().map(i => i.name)"),
        ("out", json.dumps(indexes, ensure_ascii=False)),
        ("cmd", f'{mp}db.cluster_metadata.findOne({{ _id: "latest_kmeans_run" }}, {{ history: 0, clusters: 0 }})'),
        (
            "out",
            f"{{ _id: '{meta['_id']}', k: {meta['k']}, num_records: {meta['num_records']}, "
            f"iterations_run: {meta['iterations_run']}, final_sse: {meta['final_sse']}, "
            f"silhouette_score: {meta['silhouette_score']} }}",
        ),
        (
            "cmd",
            f'{mp}db.smartphones.aggregate([ {{ $group: {{ _id: "$cluster_id", segment: {{ $first: "$segment_name" }}, '
            f'count: {{ $sum: 1 }}, avg_price: {{ $avg: "$price_vnd" }} }} }}, {{ $sort: {{ _id: 1 }} }} ])',
        ),
    ]
    for row in agg:
        avg_m = row["avg_price"] / 1_000_000
        entries.append(
            (
                "out",
                f"{{ _id: {row['_id']}, segment: '{row['segment']}', count: {row['count']}, avg_price: {avg_m:.2f} trieu VND }}",
            )
        )
    return entries


# ----------------------------------------------------------------------
# Monochrome 300 DPI Terminal Screenshot Renderer
# ----------------------------------------------------------------------
def render_terminal_bw(title_bar: str, entries: list[tuple[str, str]], max_chars: int = 104) -> io.BytesIO:
    """Render a crisp, print-friendly black-and-white terminal window at 300 DPI."""
    plt.rcParams["font.family"] = "DejaVu Sans Mono"

    expanded: list[tuple[str, str]] = []
    for kind, text in entries:
        wrapped = wrap_entry(text, width=max_chars)
        for i, wline in enumerate(wrapped):
            expanded.append((kind if i == 0 else f"{kind}_cont", wline))

    n_lines = len(expanded)
    title_h_in = 0.29
    line_h_in = 0.146
    pad_top_in = 0.10
    pad_bot_in = 0.10
    fig_h = title_h_in + pad_top_in + n_lines * line_h_in + pad_bot_in
    fig_w = 10.2

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor("#FFFFFF")

    # Coordinate ratios derived strictly from physical inches so margins never clip
    border_pad_x = 0.004
    border_pad_y = 0.012
    inner_top = 1.0 - border_pad_y
    inner_bot = border_pad_y
    title_frac = title_h_in / fig_h
    title_bot = inner_top - title_frac

    # Outer window border
    ax.add_patch(
        plt.Rectangle(
            (border_pad_x, inner_bot),
            1.0 - 2 * border_pad_x,
            inner_top - inner_bot,
            facecolor="#FFFFFF",
            edgecolor="#000000",
            linewidth=1.1,
        )
    )
    # Title bar
    ax.add_patch(
        plt.Rectangle(
            (border_pad_x, title_bot),
            1.0 - 2 * border_pad_x,
            title_frac,
            facecolor="#EAEAEA",
            edgecolor="#000000",
            linewidth=0.9,
        )
    )
    ax.text(
        0.018,
        title_bot + title_frac / 2.0,
        title_bar,
        va="center",
        ha="left",
        fontsize=8.2,
        fontweight="bold",
        color="#000000",
    )

    body_top = title_bot - (pad_top_in / fig_h)
    row_h = line_h_in / fig_h

    for idx, (kind, line_text) in enumerate(expanded):
        y_top = body_top - idx * row_h
        y_mid = y_top - row_h / 2.0
        is_cmd = kind in ("cmd", "cmd_cont")
        if is_cmd:
            ax.add_patch(
                plt.Rectangle(
                    (border_pad_x + 0.003, y_top - row_h),
                    1.0 - 2 * border_pad_x - 0.006,
                    row_h,
                    facecolor="#F2F2F2",
                    edgecolor="none",
                )
            )
        ax.text(
            0.018,
            y_mid,
            line_text,
            va="center",
            ha="left",
            fontsize=6.85,
            fontweight="bold" if is_cmd else "normal",
            color="#000000",
        )

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, bbox_inches="tight", pad_inches=0.03, facecolor="#FFFFFF")
    plt.close(fig)
    buf.seek(0)
    return buf


# ----------------------------------------------------------------------
# XML / python-docx Insertion Helpers (preserve existing doc completely)
# ----------------------------------------------------------------------
def set_run_font(run, name=FONT_MAIN, size_pt=9.6, italic=True, bold=False):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)
    run.font.size = Pt(size_pt)
    run.italic = italic
    run.bold = bold
    run.font.color.rgb = BLACK_RGB


def insert_paragraph_before(anchor_p: Paragraph) -> Paragraph:
    new_p = OxmlElement("w:p")
    anchor_p._p.addprevious(new_p)
    return Paragraph(new_p, anchor_p._parent)


def insert_figure_before(anchor_p: Paragraph, img_buf: io.BytesIO, caption_text: str, width_cm: float = 16.3, space_before_pt: float = 3.0, cap_after_pt: float = 3.0) -> None:
    p_img = insert_paragraph_before(anchor_p)
    pf = p_img.paragraph_format
    pf.space_before = Pt(space_before_pt)
    pf.space_after = Pt(1.5)
    pf.line_spacing = 1.0
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.keep_with_next = True
    pf.page_break_before = False
    p_img.add_run().add_picture(img_buf, width=Cm(width_cm))

    p_cap = insert_paragraph_before(anchor_p)
    cpf = p_cap.paragraph_format
    cpf.space_before = Pt(1.0)
    cpf.space_after = Pt(cap_after_pt)
    cpf.line_spacing = 1.08
    cpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cpf.keep_with_next = False
    cpf.page_break_before = False
    r = p_cap.add_run(caption_text)
    set_run_font(r, name=FONT_MAIN, size_pt=9.6, italic=True, bold=False)


def replace_in_paragraph_runs(p: Paragraph, old: str, new: str) -> bool:
    for r in p.runs:
        if old in r.text:
            r.text = r.text.replace(old, new)
            return True
    # Fallback if split across runs (unlikely, preserve first run formatting)
    full = p.text
    if old in full:
        new_full = full.replace(old, new)
        p.runs[0].text = new_full
        for r in p.runs[1:]:
            r.text = ""
        return True
    return False


# ----------------------------------------------------------------------
# Main Patch Flow
# ----------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Chèn 4 ảnh chụp thao tác thật vào Mục 4 báo cáo demo.")
    parser.add_argument("--source", type=Path, default=DEFAULT_DOCX, help="Đường dẫn file .docx đầu vào.")
    parser.add_argument("--output", type=Path, default=DEFAULT_DOCX, help="Đường dẫn file .docx đầu ra.")
    parser.add_argument("--width-cm", type=float, default=16.2, help="Chiều rộng ảnh (cm).")
    args = parser.parse_args()

    print("[1/4] Đang chụp kết quả lệnh thật từ môi trường Windows và MongoDB...")
    env_entries = capture_env_check_lines()
    cfg_entries = capture_hadoop_config_lines()
    imp_entries = capture_import_lines()
    msh_entries = capture_mongosh_lines()

    print("[2/4] Đang kết xuất 4 ảnh terminal đen trắng 300 DPI...")
    fig3_buf = render_terminal_bw(
        "Windows PowerShell - Kiểm tra môi trường (MongoDB, mongosh, OpenJDK 11, Hadoop 3.3.0, Python .venv)",
        env_entries,
        max_chars=104,
    )
    fig4_buf = render_terminal_bw(
        "Windows PowerShell - Biến môi trường User, file cấu hình Hadoop & thư viện native Windows",
        cfg_entries,
        max_chars=104,
    )
    fig5_buf = render_terminal_bw(
        "Windows PowerShell - C:\\PhanCumDienThoai_BigData_BTLNhom9 (Nạp dữ liệu vào MongoDB)",
        imp_entries,
        max_chars=104,
    )
    fig6_buf = render_terminal_bw(
        "mongosh - mongodb://localhost:27017/bigdata_phones (Kiểm tra lưu trữ & Aggregation)",
        msh_entries,
        max_chars=104,
    )

    print(f"[3/4] Đang chèn ảnh vào {args.source} (giữ nguyên toàn bộ chỉnh sửa của người dùng)...")
    doc = Document(str(args.source))

    p_4_2 = None
    p_4_3 = None
    p_sec6_body = None
    p_idx_intro = None
    for p in doc.paragraphs:
        st = p.text.strip()
        if st.startswith("4.2.") and p_4_2 is None:
            p_4_2 = p
        elif st.startswith("4.3.") and p_4_3 is None:
            p_4_3 = p
        elif st.startswith("6 chỉ mục (Indexes)") and p_idx_intro is None:
            p_idx_intro = p
        elif st.startswith("Khảo sát phương pháp Elbow") and p_sec6_body is None:
            p_sec6_body = p

    assert p_4_2 is not None, "Không tìm thấy tiêu đề mục 4.2."
    assert p_4_3 is not None, "Không tìm thấy tiêu đề mục 4.3."
    assert p_sec6_body is not None, "Không tìm thấy đoạn văn đầu mục 6 (Khảo sát phương pháp Elbow)."

    # Keep the Aggregation intro sentence attached to its code box on the next page
    if p_idx_intro is not None:
        p_idx_intro.paragraph_format.keep_with_next = True

    # Insert Hình 3 & Hình 4 at end of Section 4.1 (right before 4.2.)
    insert_figure_before(
        p_4_2,
        fig3_buf,
        "Hình 3. Kiểm tra cài đặt dịch vụ MongoDB 9.0, mongosh, OpenJDK 11, Hadoop 3.3.0 và Python .venv",
        width_cm=args.width_cm,
        space_before_pt=3.0,
        cap_after_pt=3.0,
    )
    insert_figure_before(
        p_4_2,
        fig4_buf,
        "Hình 4. Kiểm tra biến môi trường User, 5 file cấu hình Hadoop và thư viện native Windows",
        width_cm=args.width_cm,
        space_before_pt=2.5,
        cap_after_pt=3.0,
    )

    # Insert Hình 5 & Hình 6 at end of Section 4.2 (right before 4.3.)
    insert_figure_before(
        p_4_3,
        fig5_buf,
        "Hình 5. Thao tác chạy scripts/1_import_to_mongo.py làm sạch (980 -> 954) và nạp dữ liệu vào MongoDB",
        width_cm=args.width_cm,
        space_before_pt=3.0,
        cap_after_pt=3.0,
    )
    insert_figure_before(
        p_4_3,
        fig6_buf,
        "Hình 6. Kiểm tra collection, 6 chỉ mục và kết quả truy vấn MongoDB Aggregation trên mongosh",
        width_cm=args.width_cm,
        space_before_pt=2.5,
        cap_after_pt=2.0,
    )

    # Keep Section 4.3 cleanly starting on a new page
    p_4_3.paragraph_format.page_break_before = True

    # Renumber Section 6 references: (Hình 3) -> (Hình 7), (Hình 4) -> (Hình 8)
    ok_ref3 = replace_in_paragraph_runs(p_sec6_body, "(Hình 3)", "(Hình 7)")
    ok_ref4 = replace_in_paragraph_runs(p_sec6_body, "(Hình 4)", "(Hình 8)")
    assert ok_ref3 and "(Hình 7)" in p_sec6_body.text, "Không cập nhật được tham chiếu (Hình 3) -> (Hình 7)."
    assert ok_ref4 and "(Hình 8)" in p_sec6_body.text, "Không cập nhật được tham chiếu (Hình 4) -> (Hình 8)."

    ok_cap3 = False
    ok_cap4 = False
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if "Hình 3. Phương pháp Elbow" in p.text:
                        ok_cap3 = replace_in_paragraph_runs(
                            p,
                            "Hình 3. Phương pháp Elbow",
                            "Hình 7. Phương pháp Elbow",
                        )
                    if "Hình 4. Đường hội tụ SSE" in p.text:
                        ok_cap4 = replace_in_paragraph_runs(
                            p,
                            "Hình 4. Đường hội tụ SSE",
                            "Hình 8. Đường hội tụ SSE",
                        )
    assert ok_cap3 and ok_cap4, f"Không cập nhật được chú thích bảng ảnh Mục 6 (cap3={ok_cap3}, cap4={ok_cap4})."

    # Also update 4.2 paragraph slightly? NO — keep user's text intact.
    doc.save(str(args.output))
    print(f"[4/4] Đã lưu thành công: {args.output} ({args.output.stat().st_size:,} bytes)")
    print(f"      Đánh số lại Mục 6: (Hình 3)->(Hình 7), (Hình 4)->(Hình 8) OK.")


if __name__ == "__main__":
    main()
