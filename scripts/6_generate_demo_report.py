import io
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image, ImageOps
from pymongo import MongoClient
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CHARTS_DIR = BASE_DIR / "charts"
REPORT_DIR = BASE_DIR / "BaoCaoBTL"
OUTPUT_DOCX = REPORT_DIR / "BaoCao_Demo_Nhom09_MongoDB_Hadoop.docx"

RAW_CSV = DATA_DIR / "smartphones_raw.csv"
NORM_TXT = DATA_DIR / "phones_normalized.txt"
SCALER_JSON = DATA_DIR / "scaler_params.json"
SUMMARY_JSON = DATA_DIR / "cluster_summary.json"
HISTORY_CSV = DATA_DIR / "kmeans_history.csv"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"

# Strictly pure black text for clean black-and-white A4 laser printing
BLACK_RGB = RGBColor(0x00, 0x00, 0x00)
BLACK_HEX = "000000"
GRAY_BORDER = "555555"
HDR_BG = "EAEAEA"
ALT_BG = "F7F7F7"
CODE_BG = "F5F5F5"

FONT_MAIN = "Times New Roman"
FONT_CODE = "Consolas"
CONTENT_WIDTH_CM = 16.5


# ----------------------------------------------------------------------
# XML / Formatting Helpers
# ----------------------------------------------------------------------
def set_run_font(run, name=FONT_MAIN, size_pt=11, bold=False, italic=False):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = BLACK_RGB


def set_paragraph_spacing(p, before=0, after=2.5, line=1.18, align=WD_ALIGN_PARAGRAPH.JUSTIFY, keep_with_next=False):
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    pf.alignment = align
    pf.keep_with_next = keep_with_next


def set_cell_shading(cell, fill_hex):
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(old)
    tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=38, bottom=38, left=60, right=60):
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:tcMar")):
        tc_pr.remove(old)
    tc_pr.append(
        parse_xml(
            f'<w:tcMar {nsdecls("w")}>'
            f'<w:top w:w="{top}" w:type="dxa"/>'
            f'<w:left w:w="{left}" w:type="dxa"/>'
            f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
            f'<w:right w:w="{right}" w:type="dxa"/>'
            f'</w:tcMar>'
        )
    )


def set_cell_width_cm(cell, width_cm):
    cell.width = Cm(width_cm)
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:tcW")):
        tc_pr.remove(old)
    tc_pr.append(parse_xml(f'<w:tcW {nsdecls("w")} w:w="{int(round(width_cm * 567))}" w:type="dxa"/>'))


def set_table_fixed_layout(table, total_cm, col_widths_cm):
    tbl_pr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        for old in tbl_pr.findall(qn(tag)):
            tbl_pr.remove(old)
    tbl_pr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{int(round(total_cm * 567))}" w:type="dxa"/>'))
    tbl_pr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))
    for old in table._tbl.findall(qn("w:tblGrid")):
        table._tbl.remove(old)
    grid_xml = f'<w:tblGrid {nsdecls("w")}>' + "".join(
        f'<w:gridCol w:w="{int(round(w * 567))}"/>' for w in col_widths_cm
    ) + "</w:tblGrid>"
    tbl_pr.addnext(parse_xml(grid_xml))


def set_table_borders(table, color=GRAY_BORDER, sz="4", val="single"):
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)
    if val == "none":
        xml = (
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="none"/><w:left w:val="none"/>'
            '<w:bottom w:val="none"/><w:right w:val="none"/>'
            '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
            '</w:tblBorders>'
        )
    else:
        xml = (
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideV w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            '</w:tblBorders>'
        )
    tbl_pr.append(parse_xml(xml))


def set_row_cant_split(row):
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))


def set_row_header(row):
    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def configure_footer_page_number(section):
    section.header_distance = Cm(0.8)
    section.footer_distance = Cm(0.8)
    header = section.header
    header.is_linked_to_previous = False
    for p in header.paragraphs:
        p.clear()

    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.clear()
    set_paragraph_spacing(p, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    for xml_piece in (
        f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>',
        f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>',
        f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>',
    ):
        r = p.add_run()
        set_run_font(r, size_pt=10)
        r._r.append(parse_xml(xml_piece))
    r_val = p.add_run("1")
    set_run_font(r_val, size_pt=10)
    r_end = p.add_run()
    set_run_font(r_end, size_pt=10)
    r_end._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>'))


# ----------------------------------------------------------------------
# Content Helpers
# ----------------------------------------------------------------------
def add_h1(doc, text, space_before=8, space_after=3):
    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=space_before, after=space_after, line=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, keep_with_next=True)
    p._p.get_or_add_pPr().append(
        parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="{BLACK_HEX}"/></w:pBdr>')
    )
    r = p.add_run(text)
    set_run_font(r, size_pt=13, bold=True)
    return p


def add_h2(doc, text, space_before=6, space_after=2):
    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=space_before, after=space_after, line=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, keep_with_next=True)
    r = p.add_run(text)
    set_run_font(r, size_pt=11.5, bold=True)
    return p


def add_body(doc, segments, space_before=0, space_after=2.5, line=1.16, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size_pt=11):
    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=space_before, after=space_after, line=line, align=align)
    if isinstance(segments, str):
        r = p.add_run(segments)
        set_run_font(r, size_pt=size_pt)
    else:
        for seg in segments:
            if isinstance(seg, str):
                r = p.add_run(seg)
                set_run_font(r, size_pt=size_pt)
            else:
                txt = seg[0]
                b = seg[1] if len(seg) > 1 else False
                it = seg[2] if len(seg) > 2 else False
                is_code = seg[3] if len(seg) > 3 else False
                r = p.add_run(txt)
                if is_code:
                    set_run_font(r, name=FONT_CODE, size_pt=9.0, bold=b, italic=it)
                else:
                    set_run_font(r, size_pt=size_pt, bold=b, italic=it)
    return p


def add_dash_item(doc, lead_bold, rest_text, space_after=1.4, line=1.14, size_pt=10.8):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(0.55)
    pf.first_line_indent = Cm(-0.32)
    set_paragraph_spacing(p, before=0, after=space_after, line=line, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    rd = p.add_run("-  ")
    set_run_font(rd, size_pt=size_pt, bold=True)
    if lead_bold:
        rl = p.add_run(lead_bold)
        set_run_font(rl, size_pt=size_pt, bold=True)
    if isinstance(rest_text, str):
        rr = p.add_run(rest_text)
        set_run_font(rr, size_pt=size_pt)
    else:
        for seg in rest_text:
            if isinstance(seg, str):
                rr = p.add_run(seg)
                set_run_font(rr, size_pt=size_pt)
            else:
                txt = seg[0]
                b = seg[1] if len(seg) > 1 else False
                it = seg[2] if len(seg) > 2 else False
                is_code = seg[3] if len(seg) > 3 else False
                rr = p.add_run(txt)
                if is_code:
                    set_run_font(rr, name=FONT_CODE, size_pt=8.9, bold=b, italic=it)
                else:
                    set_run_font(rr, size_pt=size_pt, bold=b, italic=it)
    return p


def add_caption(doc, text, is_table=True, space_before=3, space_after=2):
    p = doc.add_paragraph()
    set_paragraph_spacing(
        p,
        before=space_before,
        after=space_after,
        line=1.08,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        keep_with_next=is_table,
    )
    r = p.add_run(text)
    set_run_font(r, size_pt=9.6, italic=True)
    return p


def add_code_box(doc, code_text, title=None, font_size=8.1, add_spacer=True):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, CONTENT_WIDTH_CM, [CONTENT_WIDTH_CM])
    cell = tbl.cell(0, 0)
    set_cell_width_cm(cell, CONTENT_WIDTH_CM)
    set_cell_shading(cell, CODE_BG)
    set_cell_margins(cell, top=48, bottom=48, left=105, right=90)
    cell._tc.get_or_add_tcPr().append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{GRAY_BORDER}"/>'
            f'<w:left w:val="single" w:sz="12" w:space="0" w:color="{BLACK_HEX}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{GRAY_BORDER}"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{GRAY_BORDER}"/>'
            '</w:tcBorders>'
        )
    )
    set_row_cant_split(tbl.rows[0])
    p = cell.paragraphs[0]
    set_paragraph_spacing(p, before=0, after=0, line=1.08, align=WD_ALIGN_PARAGRAPH.LEFT)
    if title:
        rt = p.add_run(title + "\n")
        set_run_font(rt, name=FONT_MAIN, size_pt=8.8, bold=True, italic=True)
    rc = p.add_run(code_text)
    set_run_font(rc, name=FONT_CODE, size_pt=font_size)
    if add_spacer:
        sp = doc.add_paragraph()
        set_paragraph_spacing(sp, before=0, after=1.5, line=1.0)


def add_styled_table(doc, headers, rows, col_widths_cm, alignments=None, font_size=8.8, cell_pad=(32, 32, 52, 52), add_spacer=True):
    total_w = sum(col_widths_cm)
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, total_w, col_widths_cm)
    set_table_borders(tbl, color=GRAY_BORDER, sz="4", val="single")

    hdr_row = tbl.rows[0]
    set_row_header(hdr_row)
    set_row_cant_split(hdr_row)
    for j, (h_text, w_cm) in enumerate(zip(headers, col_widths_cm)):
        cell = hdr_row.cells[j]
        set_cell_width_cm(cell, w_cm)
        set_cell_shading(cell, HDR_BG)
        set_cell_margins(cell, *cell_pad)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        set_paragraph_spacing(p, before=0, after=0, line=1.05, align=WD_ALIGN_PARAGRAPH.CENTER)
        r = p.add_run(h_text)
        set_run_font(r, size_pt=font_size, bold=True)

    for i, row_data in enumerate(rows):
        row = tbl.rows[i + 1]
        set_row_cant_split(row)
        bg = ALT_BG if i % 2 == 1 else "FFFFFF"
        for j, (val, w_cm) in enumerate(zip(row_data, col_widths_cm)):
            cell = row.cells[j]
            set_cell_width_cm(cell, w_cm)
            set_cell_shading(cell, bg)
            set_cell_margins(cell, *cell_pad)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            al = alignments[j] if alignments else WD_ALIGN_PARAGRAPH.LEFT
            set_paragraph_spacing(p, before=0, after=0, line=1.06, align=al)
            if isinstance(val, tuple):
                r = p.add_run(str(val[0]))
                set_run_font(r, size_pt=font_size, bold=val[1])
            else:
                r = p.add_run(str(val))
                set_run_font(r, size_pt=font_size)

    if add_spacer:
        sp = doc.add_paragraph()
        set_paragraph_spacing(sp, before=0, after=1.5, line=1.0)
    return tbl


def add_omml_equation(doc, omml_inner_xml, eq_label):
    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, CONTENT_WIDTH_CM, [14.6, 1.9])
    set_table_borders(tbl, val="none")
    set_row_cant_split(tbl.rows[0])

    c_eq = tbl.cell(0, 0)
    c_lbl = tbl.cell(0, 1)
    set_cell_width_cm(c_eq, 14.6)
    set_cell_width_cm(c_lbl, 1.9)
    set_cell_margins(c_eq, top=22, bottom=22, left=30, right=30)
    set_cell_margins(c_lbl, top=22, bottom=22, left=10, right=15)
    c_eq.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    c_lbl.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    p_eq = c_eq.paragraphs[0]
    set_paragraph_spacing(p_eq, before=0, after=0, line=1.08, align=WD_ALIGN_PARAGRAPH.CENTER)
    omml_xml = (
        '<m:oMathPara xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<m:oMath>{omml_inner_xml}</m:oMath></m:oMathPara>'
    )
    p_eq._p.append(parse_xml(omml_xml))

    p_lbl = c_lbl.paragraphs[0]
    set_paragraph_spacing(p_lbl, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.RIGHT)
    r = p_lbl.add_run(eq_label)
    set_run_font(r, size_pt=10.5)


def add_bw_image_pair(doc, left_path, left_cap, right_path, right_cap, width_cm=7.95):
    tbl = doc.add_table(rows=2, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, CONTENT_WIDTH_CM, [8.25, 8.25])
    set_table_borders(tbl, val="none")
    set_row_cant_split(tbl.rows[0])
    set_row_cant_split(tbl.rows[1])

    for col_idx, img_path in enumerate((left_path, right_path)):
        buf = to_grayscale_png(img_path)
        c_img = tbl.cell(0, col_idx)
        set_cell_width_cm(c_img, 8.25)
        set_cell_margins(c_img, top=10, bottom=8, left=15, right=15)
        c_img.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = c_img.paragraphs[0]
        set_paragraph_spacing(p, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_with_next=True)
        p.add_run().add_picture(buf, width=Cm(width_cm))

    for col_idx, cap_text in enumerate((left_cap, right_cap)):
        c_cap = tbl.cell(1, col_idx)
        set_cell_width_cm(c_cap, 8.25)
        set_cell_margins(c_cap, top=0, bottom=18, left=15, right=15)
        p = c_cap.paragraphs[0]
        set_paragraph_spacing(p, before=1, after=1, line=1.05, align=WD_ALIGN_PARAGRAPH.CENTER)
        r = p.add_run(cap_text)
        set_run_font(r, size_pt=9.2, italic=True)


# ----------------------------------------------------------------------
# Monochrome 300 DPI Figure Generators (Print-Friendly)
# ----------------------------------------------------------------------
def to_grayscale_png(img_path: Path) -> io.BytesIO:
    with Image.open(img_path) as im:
        gray = ImageOps.grayscale(im)
        gray = ImageOps.autocontrast(gray, cutoff=0.5)
        buf = io.BytesIO()
        gray.save(buf, format="PNG", dpi=(300, 300))
        buf.seek(0)
        return buf


def render_file_preview_bw(title_bar: str, lines: list[str], max_chars: int = 112, fig_h: float = 2.65) -> io.BytesIO:
    """Render a crisp, print-friendly black-and-white file preview image resembling Ảnh 1."""
    plt.rcParams["font.family"] = "DejaVu Sans Mono"

    fig, ax = plt.subplots(figsize=(10.2, fig_h))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    # Outer border
    ax.add_patch(plt.Rectangle((0.005, 0.015), 0.99, 0.97, facecolor="#FFFFFF", edgecolor="#000000", linewidth=1.1))
    # Header bar
    ax.add_patch(plt.Rectangle((0.005, 0.87), 0.99, 0.115, facecolor="#EAEAEA", edgecolor="#000000", linewidth=0.9))
    ax.text(0.02, 0.927, title_bar, va="center", ha="left", fontsize=8.4, fontweight="bold", color="#000000")

    n = len(lines)
    top_y = 0.825
    bot_y = 0.055
    step = (top_y - bot_y) / max(n - 1, 1)
    for idx, raw_line in enumerate(lines):
        y = top_y - idx * step
        display = raw_line if len(raw_line) <= max_chars else raw_line[: max_chars - 3] + "..."
        ln_str = f"{idx + 1:>2}"
        ax.text(0.032, y, ln_str, va="center", ha="right", fontsize=7.0, color="#555555")
        ax.text(0.048, y, display, va="center", ha="left", fontsize=6.9, color="#000000", fontweight="bold" if idx == 0 else "normal")

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, bbox_inches="tight", pad_inches=0.04, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


# ----------------------------------------------------------------------
# Load Real Project Facts
# ----------------------------------------------------------------------
def load_facts() -> dict:
    scaler = json.loads(SCALER_JSON.read_text(encoding="utf-8"))
    summary = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
    history_df = pd.read_csv(HISTORY_CSV)
    raw_lines = RAW_CSV.read_text(encoding="utf-8", errors="replace").splitlines()
    norm_lines = NORM_TXT.read_text(encoding="utf-8").splitlines()
    raw_df = pd.read_csv(RAW_CSV)

    X = np.loadtxt(NORM_TXT, delimiter=",", dtype=np.float64)
    km = KMeans(n_clusters=4, random_state=42, n_init=20).fit(X)
    sk_sse = float(km.inertia_)
    sk_sil = float(silhouette_score(X, km.labels_))

    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    try:
        db = client[DB_NAME]
        col = db["smartphones"]
        indexes = list(col.index_information().keys())
        sp0001 = col.find_one({"phone_id": "SP0001"}, {"_id": 0})
        stats = list(
            col.aggregate(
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
        top5 = list(
            col.aggregate(
                [
                    {"$group": {"_id": "$brand", "count": {"$sum": 1}}},
                    {"$sort": {"count": -1, "_id": 1}},
                    {"$limit": 5},
                ]
            )
        )
        c3_apple = col.count_documents({"cluster_id": 3, "brand": "Apple"})
        c3_total = col.count_documents({"cluster_id": 3})
    finally:
        client.close()

    return {
        "raw_count": len(raw_df),
        "raw_cols": len(raw_df.columns),
        "clean_count": int(summary["num_records"]),
        "dropped_count": len(raw_df) - int(summary["num_records"]),
        "raw_preview": raw_lines[:11],
        "norm_preview": norm_lines[:11],
        "scaler": scaler,
        "summary": summary,
        "history_df": history_df,
        "indexes": indexes,
        "sp0001": sp0001,
        "stats": stats,
        "top5": top5,
        "sk_sse": sk_sse,
        "sk_sil": sk_sil,
        "c3_apple": c3_apple,
        "c3_total": c3_total,
    }


# ----------------------------------------------------------------------
# Build Demo Report (A4, Pure Black, No Icons, Editable, <= 10 Pages)
# ----------------------------------------------------------------------
def build_demo_report(facts: dict) -> None:
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = FONT_MAIN
    normal.font.size = Pt(11)
    normal.font.color.rgb = BLACK_RGB

    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.5)
    sec.right_margin = Cm(2.0)
    configure_footer_page_number(sec)

    st = facts["stats"]
    summary = facts["summary"]
    clusters = sorted(summary["clusters"], key=lambda c: c["cluster_id"])
    top5_str = ", ".join(f"{b['_id']} ({b['count']} mẫu)" for b in facts["top5"])

    # ---- TITLE HEADER (mirroring Ảnh 1 clean demo report style) ----
    p_title = doc.add_paragraph()
    set_paragraph_spacing(p_title, before=0, after=3, line=1.18, align=WD_ALIGN_PARAGRAPH.LEFT)
    r_title = p_title.add_run("Báo cáo demo: Phân cụm điện thoại di động với MongoDB và Hadoop")
    set_run_font(r_title, size_pt=14.6, bold=True)

    p_meta = doc.add_paragraph()
    set_paragraph_spacing(p_meta, before=0, after=1.5, line=1.12, align=WD_ALIGN_PARAGRAPH.LEFT)
    r_m1 = p_meta.add_run("Nhóm: 9 (Lớp 66TTNT1)   |   Hệ quản trị CSDL: MongoDB 9.0   |   Giảng viên hướng dẫn: Phương Thảo")
    set_run_font(r_m1, size_pt=10.5, bold=False)

    p_mem = doc.add_paragraph()
    set_paragraph_spacing(p_mem, before=0, after=6, line=1.12, align=WD_ALIGN_PARAGRAPH.LEFT)
    p_mem._p.get_or_add_pPr().append(
        parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="4" w:color="{BLACK_HEX}"/></w:pBdr>')
    )
    r_mem = p_mem.add_run(
        "Thành viên: Nguyễn Ngọc Thành (2451261059), Đỗ Hải Anh (2451260969), Vũ Đức Hải Nam (2451261036)"
    )
    set_run_font(r_mem, size_pt=10.5)

    # ==================================================================
    # 1. MỤC TIÊU
    # ==================================================================
    add_h1(doc, "1. Mục tiêu", space_before=5, space_after=2.5)
    add_body(
        doc,
        [
            "Đề tài áp dụng mô hình ",
            ("MapReduce", True),
            " trên ",
            ("Apache Hadoop 3.3.0", True),
            " vào thuật toán ",
            ("K-Means", True),
            " (viết bằng Java 11) để phân cụm ",
            (f"{facts['clean_count']} mẫu điện thoại di động", True),
            " dựa trên 5 đặc trưng định lượng gồm: giá bán (VNĐ), dung lượng RAM (GB), bộ nhớ trong (GB), dung lượng pin (mAh) và độ phân giải camera chính (MP). Toàn bộ dữ liệu sản phẩm và kết quả phân cụm được lưu trữ trên hệ quản trị CSDL ",
            ("MongoDB 9.0", True),
            ". Mục đích là tìm ra các nhóm phân khúc điện thoại có cấu hình và mức giá tương đồng, hỗ trợ tra cứu, thống kê thị trường và dự đoán phân khúc cho một mẫu điện thoại mới.",
        ],
    )

    # ==================================================================
    # 2. CHỌN BỘ DỮ LIỆU DÙNG TRONG BÀI TẬP LỚN
    # ==================================================================
    add_h1(doc, "2. Bộ dữ liệu dùng trong bài tập lớn", space_before=6, space_after=2.5)
    add_body(
        doc,
        [
            "Bộ dữ liệu gốc sử dụng là file CSV ",
            ("smartphones_cleaned_v6.csv", False, False, True),
            " (lưu tại ",
            ("data/smartphones_raw.csv", False, False, True),
            f", nguồn: github.com/adas754/sql_notes_1), gồm ",
            (f"{facts['raw_count']} dòng gốc", True),
            f" và ",
            (f"{facts['raw_cols']} cột thông tin", True),
            " (brand_name, model, price, has_5g, has_nfc, has_ir_blaster, processor_brand, battery_capacity, fast_charging_available, ram_capacity, internal_memory, screen_size, os, primary_camera_rear,...). Trước khi nạp vào MongoDB, nhóm thực hiện làm sạch dữ liệu bằng ",
            ("scripts/1_import_to_mongo.py", False, False, True),
            ":",
        ],
    )
    add_dash_item(doc, "Quy đổi tiền tệ: ", "Chuyển giá bán từ INR sang VNĐ theo tỷ giá 1 INR = 300 VNĐ, lưu số nguyên ở trường price_vnd.")
    add_dash_item(doc, "Loại dữ liệu thiếu và ngoại lai: ", "Loại dòng thiếu/giá trị <= 0 ở các cột cốt lõi; giữ giá trong [1.000.000; 60.000.000] VNĐ, RAM trong [2; 24] GB, pin trong [1.500; 7.000] mAh.")
    add_dash_item(doc, "Kết quả sau làm sạch: ", f"Loại {facts['dropped_count']} dòng (11 mẫu Apple thiếu battery_capacity, 4 mẫu siêu sang > 60 triệu VNĐ, 7 mẫu RAM 1 GB, 4 mẫu pin 8.000-22.000 mAh), giữ lại {facts['clean_count']} bản ghi sạch. Top 5 hãng nhiều mẫu nhất: {top5_str}.")

    add_caption(doc, "Bảng 1. Thống kê 5 đặc trưng số của 954 mẫu điện thoại (đọc từ MongoDB)", is_table=True)
    add_styled_table(
        doc,
        headers=["STT", "Tên đặc trưng", "Đơn vị", "Nhỏ nhất", "Lớn nhất", "Trung bình"],
        rows=[
            ["1", "price_vnd (Giá bán)", "VNĐ", f"{st['price_min']:,.0f}", f"{st['price_max']:,.0f}", f"{st['price_avg']:,.0f}"],
            ["2", "specs.ram_gb (RAM)", "GB", f"{st['ram_min']:,.1f}", f"{st['ram_max']:,.1f}", f"{st['ram_avg']:,.2f}"],
            ["3", "specs.storage_gb (Bộ nhớ trong)", "GB", f"{st['storage_min']:,.1f}", f"{st['storage_max']:,.1f}", f"{st['storage_avg']:,.2f}"],
            ["4", "specs.battery_mah (Dung lượng pin)", "mAh", f"{st['battery_min']:,.0f}", f"{st['battery_max']:,.0f}", f"{st['battery_avg']:,.2f}"],
            ["5", "specs.camera_mp (Camera chính)", "MP", f"{st['camera_min']:,.1f}", f"{st['camera_max']:,.1f}", f"{st['camera_avg']:,.2f}"],
        ],
        col_widths_cm=[1.1, 5.6, 1.7, 2.7, 2.7, 2.7],
        alignments=[
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
        ],
        font_size=9.0,
        cell_pad=(28, 28, 50, 50),
    )

    p_fig1 = doc.add_paragraph()
    set_paragraph_spacing(p_fig1, before=2, after=1.5, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_with_next=True)
    p_fig1.add_run().add_picture(
        render_file_preview_bw("data/smartphones_raw.csv (10 dòng dữ liệu đầu tiên trên tổng 980 dòng gốc)", facts["raw_preview"], max_chars=112, fig_h=2.45),
        width=Cm(16.3),
    )
    add_caption(doc, "Hình 1. File dữ liệu điện thoại gốc smartphones_raw.csv", is_table=False, space_before=1, space_after=3)

    p_fig2 = doc.add_paragraph()
    set_paragraph_spacing(p_fig2, before=1, after=1.5, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_with_next=True)
    p_fig2.add_run().add_picture(
        render_file_preview_bw("data/phones_normalized.txt (11 dòng đầu sau chuẩn hóa Min-Max đẩy lên HDFS /phone-input/)", facts["norm_preview"], max_chars=96, fig_h=2.35),
        width=Cm(16.3),
    )
    add_caption(doc, "Hình 2. File 5 đặc trưng đã chuẩn hóa về [0, 1] dùng làm đầu vào cho Hadoop MapReduce", is_table=False, space_before=1, space_after=2)

    add_body(
        doc,
        [
            "Hiện trạng nạp dữ liệu: cả 954 bản ghi điện thoại sạch đã được nạp đầy đủ vào MongoDB (",
            ("bigdata_phones.smartphones", False, False, True),
            "), đồng thời đã xuất file chuẩn hóa (",
            ("phones_normalized.txt", False, False, True),
            ", 42.930 bytes) lên HDFS để chạy phân cụm MapReduce và cập nhật kết quả ngược lại MongoDB.",
        ],
        space_after=2.5,
    )

    # ==================================================================
    # 3. CHỌN HỆ QUẢN TRỊ CSDL NÀO?
    # ==================================================================
    add_h1(doc, "3. Lựa chọn hệ quản trị cơ sở dữ liệu MongoDB", space_before=8, space_after=2.5)
    add_body(
        doc,
        [
            "Bản báo cáo demo này trình bày riêng cho hệ quản trị cơ sở dữ liệu ",
            ("MongoDB (NoSQL hướng tài liệu, phiên bản 9.0)", True),
            " - theo yêu cầu mỗi hệ quản trị CSDL trình bày thành một bản báo cáo riêng tối đa 10 trang. Nhóm lựa chọn MongoDB thay cho hệ quản trị CSDL quan hệ (RDBMS) truyền thống vì 4 lý do chính:",
        ],
    )
    add_dash_item(doc, "Phù hợp dữ liệu bán cấu trúc: ", "Mỗi điện thoại lưu trọn trong một Document JSON có object lồng nhau (specs chứa RAM, ROM, pin, camera, màn hình) và mảng động (features gồm 5G, NFC, Fast Charging, IR Blaster), không cần tách nhiều bảng và thực hiện JOIN phức tạp.")
    add_dash_item(doc, "Lược đồ linh hoạt (Schema-less): ", "Sau khi chạy thuật toán K-Means trên Hadoop, có thể bổ sung trực tiếp các trường cluster_id, segment_name, dist_to_centroid vào từng Document bằng lệnh $set mà không cần chạy ALTER TABLE.")
    add_dash_item(doc, "Hỗ trợ truy vấn tổng hợp và chỉ mục mạnh: ", "Aggregation Pipeline ($group, $match, $sort) kết hợp các chỉ mục (Index) giúp tính toán nhanh thống kê từng phân khúc, lọc đa điều kiện và hiển thị trực tiếp lên ứng dụng web.")
    add_dash_item(doc, "Tích hợp thuận tiện với quy trình Big Data: ", "Làm việc tự nhiên với Python (thư viện pymongo) và định dạng JSON/CSV để trung chuyển dữ liệu giữa MongoDB và HDFS.")

    # ==================================================================
    # 4. CÁCH CÀI ĐẶT, LƯU TRỮ TRÊN MONGODB VÀ CÁC LỖI GẶP PHẢI
    # ==================================================================
    add_h1(doc, "4. Cài đặt, lưu trữ trên MongoDB và các lỗi gặp phải", space_before=7, space_after=2.5)

    add_h2(doc, "4.1. Cách cài đặt môi trường thuần Windows")
    add_body(
        doc,
        "Toàn bộ hệ thống được cài đặt thuần Windows 11 (không dùng WSL2 hay Docker) tại thư mục C:\\PhanCumDienThoai_BigData_BTLNhom9 để dễ sao chép và chạy demo trên laptop Windows của các thành viên khác. Trình tự cài đặt gồm 4 phần:",
    )
    add_dash_item(doc, "Bước 1 - Cài MongoDB 9.0 và mongosh 2.14.4: ", ["Cài gói MSI MongoDB Community Server với tùy chọn ", ("Install MongoD as a Service", True), " (dịch vụ chạy nền ở cổng ", ("127.0.0.1:27017", False, False, True), "). Cài thêm ", ("mongosh", False, False, True), ". Kiểm tra bằng lệnh: ", ("mongosh --eval \"db.runCommand({ ping: 1 })\"", False, False, True), " trả về ", ("{ ok: 1 }", False, False, True), "."])
    add_dash_item(doc, "Bước 2 - Cài OpenJDK 11 (Eclipse Temurin 11.0.33.1+1): ", ["Giải nén vào ", ("C:\\Java\\jdk-11", False, False, True), " (không dấu cách), đặt biến User ", ("JAVA_HOME = C:\\Java\\jdk-11", False, False, True), " và đưa ", ("C:\\Java\\jdk-11\\bin", False, False, True), " lên đầu User Path."])
    add_dash_item(doc, "Bước 3 - Cài Hadoop 3.3.0: ", ["Giải nén vào ", ("C:\\hadoop", False, False, True), ", đặt biến User ", ("HADOOP_HOME", False, False, True), " và ", ("HADOOP_MAPRED_HOME", False, False, True), " trỏ về ", ("C:\\hadoop", False, False, True), ". Bổ sung ", ("winutils.exe", False, False, True), " (112.640 B) và ", ("hadoop.dll", False, False, True), " (87.040 B) vào ", ("C:\\hadoop\\bin\\", False, False, True), " (chép thêm ", ("hadoop.dll", False, False, True), " vào ", ("C:\\Windows\\System32\\", False, False, True), "). Cấu hình 5 file trong ", ("C:\\hadoop\\etc\\hadoop\\", False, False, True), ": ", ("core-site.xml", False, False, True), " (hdfs://localhost:9000), ", ("hdfs-site.xml", False, False, True), " (replication = 1, đường dẫn namenode/datanode), ", ("yarn-site.xml", False, False, True), " (mapreduce_shuffle), ", ("mapred-site.xml", False, False, True), " (khai báo HADOOP_MAPRED_HOME), ", ("hadoop-env.cmd", False, False, True), " (JAVA_HOME=C:\\Java\\jdk-11). Chạy ", ("hdfs namenode -format", False, False, True), " đúng 1 lần rồi bật ", ("start-dfs.cmd", False, False, True), "."])
    add_dash_item(doc, "Bước 4 - Cài Python 3.12.10 và môi trường ảo .venv: ", ["Chạy ", ("python -m venv .venv", False, False, True), " và cài thư viện từ ", ("requirements.txt", False, False, True), " bằng ", (".venv\\Scripts\\python.exe -m pip install -r requirements.txt", False, False, True), " (pymongo, pandas, numpy, scikit-learn, matplotlib, seaborn, streamlit, python-docx)."])

    add_h2(doc, "4.2. Cách lưu trữ dữ liệu trong MongoDB")
    add_body(
        doc,
        [
            "Database ",
            ("bigdata_phones", True, False, True),
            " gồm 2 collection: (1) ",
            ("smartphones", True, False, True),
            " lưu 954 document sản phẩm (thêm trường ",
            ("cluster_id, segment_name, dist_to_centroid", False, False, True),
            " sau khi chạy MapReduce); (2) ",
            ("cluster_metadata", True, False, True),
            " lưu document ",
            ("_id: \"latest_kmeans_run\"", False, False, True),
            " chứa thông số phiên chạy (K, số vòng lặp, SSE, Silhouette Score, lịch sử hội tụ và thống kê 4 tâm cụm). Ví dụ 1 document thực tế (",
            ("SP0001", True),
            "):",
        ],
    )
    add_code_box(doc, json.dumps(facts["sp0001"], ensure_ascii=False, indent=2), title="Document mẫu trong bigdata_phones.smartphones (SP0001):", font_size=7.9)
    add_body(
        doc,
        [
            "6 chỉ mục (Indexes) đã tạo trên ",
            ("smartphones", False, False, True),
            ": ",
            (", ".join(facts["indexes"]), False, False, True),
            " (trong đó ",
            ("idx_phone_id", False, False, True),
            " là unique index đảm bảo ánh xạ 1-1 khi cập nhật kết quả từ HDFS). Câu truy vấn MongoDB Aggregation dùng để thống kê 4 phân khúc:",
        ],
    )
    agg_code = (
        'db.smartphones.aggregate([\n'
        '  { $group: { _id: "$cluster_id", segment_name: { $first: "$segment_name" },\n'
        '              count: { $sum: 1 }, avg_price_vnd: { $avg: "$price_vnd" },\n'
        '              avg_ram_gb: { $avg: "$specs.ram_gb" }, avg_battery_mah: { $avg: "$specs.battery_mah" } } },\n'
        '  { $sort: { _id: 1 } }\n'
        '])'
    )
    add_code_box(doc, agg_code, title="Truy vấn MongoDB Aggregation thống kê từng cụm:", font_size=7.9)

    h43 = add_h2(doc, "4.3. Các lỗi gặp phải và cách khắc phục", space_before=4, space_after=2)
    h43.paragraph_format.page_break_before = True
    add_body(
        doc,
        "Bảng 2 ghi nhận đầy đủ các lỗi thực tế phát sinh trong quá trình cài đặt, tiền xử lý, lưu trữ trên MongoDB và chạy Hadoop MapReduce trên Windows cùng cách xử lý đã áp dụng.",
    )
    add_caption(doc, "Bảng 2. Nhật ký các lỗi gặp phải và cách khắc phục", is_table=True)
    add_styled_table(
        doc,
        headers=["STT", "Giai đoạn", "Lỗi gặp phải", "Nguyên nhân", "Cách khắc phục"],
        rows=[
            ["1", "Cài Java & biên dịch", "Xung đột phiên bản Java (lệnh javac mặc định gọi Java 8 thay vì Java 11).", "System PATH đặt Oracle JDK 8 (javapath) đứng trước User Path chứa OpenJDK 11.", "Ghi cứng JAVA_HOME=C:\\Java\\jdk-11 trong hadoop-env.cmd và gọi thẳng C:\\Java\\jdk-11\\bin\\javac.exe khi biên dịch."],
            ["2", "Cài Hadoop Windows", "Thiếu thư viện native (ExitCodeException / UnsatisfiedLinkError: winutils, hadoop.dll).", "Gói Apache Hadoop 3.3.0 gốc không kèm sẵn các file nhị phân cho Windows.", "Tải winutils.exe và hadoop.dll nhánh hadoop-3.3.0 chép vào C:\\hadoop\\bin\\ và sao chép hadoop.dll sang C:\\Windows\\System32\\."],
            ["3", "Cấu hình YARN", "Không tìm thấy lớp MRAppMaster khi khởi chạy job MapReduce trên YARN.", "Thiếu biến HADOOP_MAPRED_HOME cho các container thực thi trên Windows.", "Đặt HADOOP_MAPRED_HOME=C:\\hadoop cho cả yarn.app.mapreduce.am.env, mapreduce.map.env và mapreduce.reduce.env trong mapred-site.xml."],
            ["4", "Làm sạch dữ liệu", "26 bản ghi thiếu trường cốt lõi hoặc ngoại lai cực trị làm lệch tâm cụm.", "11 mẫu Apple thiếu battery_capacity; 4 máy > 60 triệu VNĐ; 7 máy RAM 1 GB; 4 máy pin 8.000-22.000 mAh.", "Lọc trong 1_import_to_mongo.py (dropna + giá [1; 60] triệu, RAM [2; 24] GB, pin [1.500; 7.000] mAh), giữ lại 954 mẫu sạch."],
            ["5", "Đổi tên thư mục dự án", "Wrapper .exe trong .venv trỏ về đường dẫn cũ C:\\PhoneClustering_BigData.", "Virtualenv lưu đường dẫn tuyệt đối tại thời điểm tạo trước khi đổi tên thư mục.", "Dùng đường dẫn tương đối Path(__file__).resolve().parent.parent trong mọi script Python và gọi qua .venv\\Scripts\\python.exe -m ..."],
            ["6", "HDFS ACL & NodeManager", "NameNode/DataNode báo Access is denied; NodeManager báo rwxrwxr-x thay vì rwxr-xr-x ở usercache.", "Format khi chạy Admin; trên tài khoản Windows cục bộ Owner trùng Group khiến winutils cộng quyền ghi; NodeManager tạo lại usercache mỗi lần bật.", "Chạy takeown + icacls cấp quyền cho HAINAM\\vuhai trên C:\\hadoop\\data, C:\\tmp; bỏ DistributedCache symlink; dùng ToolRunner hỗ trợ -D mapreduce.framework.name=local (đọc/ghi HDFS thật)."],
            ["7", "Chạy qua PowerShell 5.1", "NumberFormatException: For input string: \"/phone-kmeans\" khi truyền -Dmapreduce.framework.name=local.", "PowerShell 5.1 tự tách chuỗi không ngoặc quanh dấu = và dấu chấm thành 2 đối số riêng.", "Truyền tách 2 token \"-D\", \"mapreduce.framework.name=local\" trong lệnh chạy, build_and_run.ps1 và run_all.bat."],
        ],
        col_widths_cm=[0.85, 2.35, 3.9, 4.3, 5.1],
        alignments=[WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.2,
        cell_pad=(28, 28, 46, 46),
    )

    # ==================================================================
    # 5. THUẬT TOÁN K-MEANS TRÊN MÔ HÌNH MAPREDUCE
    # ==================================================================
    add_h1(doc, "5. Thuật toán K-Means trên mô hình MapReduce", space_before=6, space_after=2.5)

    add_h2(doc, "5.1. Chuẩn hóa dữ liệu đầu vào (Min-Max Scaling)")
    add_body(
        doc,
        "Năm đặc trưng số có đơn vị và biên độ chênh lệch lớn (giá bán từ 1,05 đến 60 triệu VNĐ trong khi RAM chỉ từ 2 đến 18 GB). Nếu không chuẩn hóa, khoảng cách Euclid sẽ bị chi phối gần như hoàn toàn bởi giá bán. Do đó, scripts/2_mongo_to_hdfs.py thực hiện chuẩn hóa Min-Max đưa cả 5 chiều về đoạn [0, 1] và lưu thông số min/max vào data/scaler_params.json để giải chuẩn hóa tâm cụm và chuẩn hóa máy mới:",
    )
    eq1 = (
        '<m:sSubSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sub><m:r><m:t>ij</m:t></m:r></m:sub><m:sup><m:r><m:t>′</m:t></m:r></m:sup></m:sSubSup>'
        '<m:r><m:t> = </m:t></m:r>'
        '<m:f>'
        '<m:num><m:sSub><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sub><m:r><m:t>ij</m:t></m:r></m:sub></m:sSub>'
        '<m:r><m:t> − </m:t></m:r>'
        '<m:sSub><m:e><m:r><m:rPr><m:nor/></m:rPr><m:t>min</m:t></m:r></m:e><m:sub><m:r><m:t>j</m:t></m:r></m:sub></m:sSub></m:num>'
        '<m:den><m:sSub><m:e><m:r><m:rPr><m:nor/></m:rPr><m:t>max</m:t></m:r></m:e><m:sub><m:r><m:t>j</m:t></m:r></m:sub></m:sSub>'
        '<m:r><m:t> − </m:t></m:r>'
        '<m:sSub><m:e><m:r><m:rPr><m:nor/></m:rPr><m:t>min</m:t></m:r></m:e><m:sub><m:r><m:t>j</m:t></m:r></m:sub></m:sSub></m:den>'
        '</m:f>'
    )
    add_omml_equation(doc, eq1, "(1)")
    add_body(
        doc,
        ["Dữ liệu sau chuẩn hóa (954 dòng, mỗi dòng 5 số thực làm tròn 6 chữ số thập phân, phân tách bằng dấu phẩy, không header/BOM) được đẩy lên HDFS tại ", ("/phone-input/phones_normalized.txt", False, False, True), "."],
        space_after=2,
    )

    add_h2(doc, "5.2. Các bước của thuật toán K-Means (tuần tự)")
    add_dash_item(doc, "Bước 1 - Khởi tạo tâm cụm: ", "Chọn K = 4 tâm ban đầu c0, c1, c2, c3 bằng phương pháp K-Means++ (seed = 42) giúp các tâm khởi tạo trải đều trong không gian dữ liệu, hạn chế cực tiểu cục bộ.")
    add_dash_item(doc, "Bước 2 - Tính khoảng cách và gán cụm: ", "Với mỗi điểm dữ liệu x'i trong [0, 1]^5, tính khoảng cách Euclid 5 chiều tới từng tâm cụm ck theo công thức (2), rồi gán x'i vào cụm k* có khoảng cách nhỏ nhất:")
    eq2 = (
        '<m:r><m:t>d(</m:t></m:r>'
        '<m:sSubSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sub><m:r><m:t>i</m:t></m:r></m:sub><m:sup><m:r><m:t>′</m:t></m:r></m:sup></m:sSubSup>'
        '<m:r><m:t>, </m:t></m:r><m:sSub><m:e><m:r><m:t>c</m:t></m:r></m:e><m:sub><m:r><m:t>k</m:t></m:r></m:sub></m:sSub>'
        '<m:r><m:t>) = </m:t></m:r>'
        '<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>'
        '<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/></m:naryPr>'
        '<m:sub><m:r><m:t>j=1</m:t></m:r></m:sub><m:sup><m:r><m:t>5</m:t></m:r></m:sup>'
        '<m:e><m:sSup><m:e><m:r><m:t>(</m:t></m:r>'
        '<m:sSubSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sub><m:r><m:t>ij</m:t></m:r></m:sub><m:sup><m:r><m:t>′</m:t></m:r></m:sup></m:sSubSup>'
        '<m:r><m:t> − </m:t></m:r>'
        '<m:sSub><m:e><m:r><m:t>c</m:t></m:r></m:e><m:sub><m:r><m:t>kj</m:t></m:r></m:sub></m:sSub>'
        '<m:r><m:t>)</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:e></m:nary>'
        '</m:e></m:rad>'
    )
    add_omml_equation(doc, eq2, "(2)")
    add_dash_item(doc, "Bước 3 - Cập nhật tâm cụm: ", "Với mỗi cụm Ck, tính lại tọa độ tâm mới ck_new bằng trung bình cộng từng chiều của toàn bộ các điểm thuộc cụm Ck (nếu có cụm rỗng thì giữ nguyên tâm cũ).")
    add_dash_item(doc, "Bước 4 - Đánh giá hàm mục tiêu SSE: ", "Tính tổng bình phương khoảng cách nội cụm (Sum of Squared Errors) theo công thức (3) để theo dõi mức độ hội tụ qua từng vòng lặp:")
    eq3 = (
        '<m:r><m:rPr><m:nor/></m:rPr><m:t>SSE</m:t></m:r><m:r><m:t> = </m:t></m:r>'
        '<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/></m:naryPr>'
        '<m:sub><m:r><m:t>k=0</m:t></m:r></m:sub><m:sup><m:r><m:t>K−1</m:t></m:r></m:sup>'
        '<m:e><m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/><m:supHide m:val="1"/></m:naryPr>'
        '<m:sub><m:r><m:t>x′ᵢ∈Cₖ</m:t></m:r></m:sub><m:sup/>'
        '<m:e><m:sSup><m:e><m:r><m:t>d(</m:t></m:r>'
        '<m:sSubSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sub><m:r><m:t>i</m:t></m:r></m:sub><m:sup><m:r><m:t>′</m:t></m:r></m:sup></m:sSubSup>'
        '<m:r><m:t>, </m:t></m:r><m:sSub><m:e><m:r><m:t>c</m:t></m:r></m:e><m:sub><m:r><m:t>k</m:t></m:r></m:sub></m:sSub>'
        '<m:r><m:t>)</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:e></m:nary></m:e></m:nary>'
    )
    add_omml_equation(doc, eq3, "(3)")
    add_dash_item(doc, "Bước 5 - Kiểm tra điều kiện dừng: ", "Tính max_shift = max_k d(ck_old, ck_new). Lặp lại Bước 2-4 cho đến khi max_shift < epsilon = 0.0001 hoặc đạt giới hạn 20 vòng lặp.")

    add_h2(doc, "5.3. Các bước triển khai K-Means bằng mô hình MapReduce (Java 11)")
    add_body(
        doc,
        "Mã nguồn Java 11 đặt tại mapreduce/src/kmeans/, được biên dịch bằng C:\\Java\\jdk-11\\bin\\javac.exe và đóng gói thành mapreduce/kmeans.jar (18.157 bytes). Mỗi vòng lặp K-Means chạy như một job MapReduce độc lập gồm 7 bước:",
    )
    add_dash_item(doc, "Bước 1 - Input: ", "Đọc dữ liệu /phone-input/phones_normalized.txt và tâm cụm hiện tại /phone-kmeans/centroids/iter_t.txt trực tiếp từ HDFS qua FileSystem API (không dùng DistributedCache symlink).")
    add_dash_item(doc, "Bước 2 - Splitting: ", "TextInputFormat chia file đầu vào thành các cặp <byteOffset, line> gửi cho các Mapper.")
    add_dash_item(doc, "Bước 3 - Mapping (KMeansMapper): ", "Trong setup() nạp K tâm cụm; ở map() tách 5 số thực, tính khoảng cách Euclid bình phương tới K tâm, chọn cụm gần nhất k*, tăng counter TOTAL_POINTS và SSE_SCALED = round(d^2 * 10^6), rồi phát cặp <k*, \"x0,x1,x2,x3,x4,1\">.")
    add_dash_item(doc, "Bước 4 - Combining (KMeansCombiner): ", "Cộng dồn tổng từng chiều và số điểm cục bộ ngay tại phía map (độ chính xác 10 chữ số thập phân), giảm lượng bản ghi truyền qua mạng từ 954 dòng xuống tối đa 4 bản ghi mỗi split.")
    add_dash_item(doc, "Bước 5 - Shuffling & Sorting: ", "Hệ thống gom nhóm toàn bộ vector tổng cục bộ có cùng khóa cluster_id và sắp tăng dần chuyển tới Reducer (setNumReduceTasks(1)).")
    add_dash_item(doc, "Bước 6 - Reducing (KMeansReducer): ", "Cộng tổng toàn cục cho từng cluster_id, chia cho totalCount để ra tọa độ tâm mới và ghi <cluster_id>\\t<c0..c4>\\t<totalCount> ra HDFS /phone-kmeans/iter_<t+1>/part-r-00000.")
    add_dash_item(doc, "Bước 7 - Kiểm tra hội tụ, lặp và gán nhãn cuối: ", "KMeansDriver tính max_shift giữa tâm cũ và tâm mới, ghi history.csv. Khi hội tụ, sắp xếp lại K tâm theo price_vnd tăng dần (ghi final_centroids.txt) rồi chạy job PhoneKMeans-FinalAssign (AssignMapper + AssignReducer sắp theo byteOffset) để xuất đúng thứ tự 0..953 khớp 1-1 với SP0001..SP0954 trong MongoDB.")

    add_caption(doc, "Bảng 3. Các class Java 11 trong mapreduce/kmeans.jar và cặp Key/Value", is_table=True)
    add_styled_table(
        doc,
        headers=["Tên class (file)", "Key/Value đầu vào", "Key/Value đầu ra", "Vai trò"],
        rows=[
            ["KMeansMapper\n(KMeansMapper.java)", "LongWritable: byteOffset\nText: \"x0..x4\"", "IntWritable: clusterId\nText: \"x0..x4,1\"", "Nạp tâm từ HDFS, tìm cụm gần nhất, tăng counter TOTAL_POINTS và SSE_SCALED."],
            ["KMeansCombiner\n(KMeansCombiner.java)", "IntWritable: clusterId\nIterable<Text>: vector,cnt", "IntWritable: clusterId\nText: \"sum0..sum4,cnt\"", "Gộp tổng cục bộ và đếm số điểm ngay tại Map để giảm dữ liệu shuffle."],
            ["KMeansReducer\n(KMeansReducer.java)", "IntWritable: clusterId\nIterable<Text>: sum,cnt", "IntWritable: clusterId\nText: \"c0..c4\\ttotalCnt\"", "Tính tọa độ tâm cụm mới (trung bình cộng) cho vòng lặp kế tiếp."],
            ["KMeansDriver\n(KMeansDriver.java)", "CLI: input, output,\nK, maxIter, epsilon", "final_centroids.txt\nhistory.csv", "Điều phối ToolRunner, K-Means++ (seed=42), lặp hội tụ và sắp tâm theo giá."],
            ["AssignMapper &\nAssignReducer", "LongWritable: byteOffset\nText: \"x0..x4\"", "IntWritable: index (0..953)\nText: \"cid\\tdist\\tx0..x4\"", "Gán nhãn cuối cùng, tính khoảng cách tới tâm, giữ thứ tự SP0001..SP0954."],
        ],
        col_widths_cm=[3.4, 3.85, 3.95, 5.3],
        alignments=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.3,
        cell_pad=(28, 28, 48, 48),
    )

    run_cmd = (
        "hadoop.cmd jar mapreduce\\kmeans.jar kmeans.KMeansDriver `\n"
        "  -D mapreduce.framework.name=local /phone-input/phones_normalized.txt /phone-kmeans 4 20 0.0001"
    )
    add_code_box(doc, run_cmd, title="Lệnh thực thi job Hadoop MapReduce K-Means (đọc/ghi trực tiếp HDFS thật):", font_size=8.0)

    # ==================================================================
    # 6. KẾT QUẢ THỰC NGHIỆM DEMO
    # ==================================================================
    h6 = add_h1(doc, "6. Kết quả thực nghiệm demo", space_before=2, space_after=2.5)
    h6.paragraph_format.page_break_before = True
    add_body(
        doc,
        [
            "Khảo sát phương pháp Elbow từ K = 2 đến K = 8 (Hình 3) cho thấy tại ",
            ("K = 4", True),
            " đường SSE gập rõ rệt (69,1 -> 54,0 -> 44,6) và các cụm mang ý nghĩa phân khúc rõ ràng. Chạy Hadoop MapReduce K-Means (Java 11, K = 4, maxIter = 20, epsilon = 0,0001) cho kết quả SSE giảm đơn điệu từ ",
            ("94,754850", True),
            " (vòng 1) xuống ",
            ("52,284821", True),
            " (vòng 2) và hội tụ tại vòng 20 với ",
            (f"Final SSE = {summary['final_sse']:.6f}", True),
            ", ",
            ("max_shift = 0,000000", True),
            " (Hình 4). Chỉ số ",
            (f"Silhouette Score = {summary['silhouette_score']:.4f}", True),
            f" (đối chiếu scikit-learn KMeans K=4: SSE = {facts['sk_sse']:.4f}, Silhouette = {facts['sk_sil']:.4f}).",
        ],
        space_after=1.5,
        line=1.11,
        size_pt=10.4,
    )

    add_bw_image_pair(
        doc,
        CHARTS_DIR / "1_elbow_method.png",
        "Hình 3. Phương pháp Elbow & Silhouette (K = 2..8)",
        CHARTS_DIR / "2_sse_convergence.png",
        "Hình 4. Đường hội tụ SSE qua 20 vòng lặp MapReduce",
        width_cm=6.85,
    )

    add_caption(doc, "Bảng 4. Thống kê 4 phân khúc điện thoại đọc trực tiếp từ MongoDB sau khi cập nhật kết quả", is_table=True, space_before=1.5, space_after=1.5)
    c_rows = []
    for cl in clusters:
        sm = cl["stats_mongo"]
        rep = cl["representative_phone"]
        rep_model = rep["model"]
        rep_label = rep_model if rep_model.lower().startswith(rep["brand"].lower()) else f"{rep['brand']} {rep_model}"
        top_b = ", ".join(f"{b['brand']} ({b['count']})" for b in cl["top_brands"])
        c_rows.append(
            [
                (str(cl["cluster_id"]), True),
                (cl["segment_name"], True),
                f"{cl['count']} ({cl['share_pct']:.1f}%)",
                f"{sm['avg_price_vnd']/1e6:.2f}\n({sm['min_price_vnd']/1e6:.1f}-{sm['max_price_vnd']/1e6:.1f})",
                f"{sm['avg_ram_gb']:.2f} GB\n{sm['avg_storage_gb']:.1f} GB",
                f"{sm['avg_battery_mah']:,.0f} mAh\n{sm['avg_camera_mp']:.1f} MP",
                top_b,
                f"{rep_label}\n({rep['phone_id']})",
            ]
        )
    add_styled_table(
        doc,
        headers=["Cụm", "Phân khúc", "Số mẫu\n(Tỷ lệ)", "Giá TB (tr)\n(Min-Max)", "RAM TB\nROM TB", "Pin TB\nCam TB", "Top 3 hãng", "Mẫu gần tâm nhất"],
        rows=c_rows,
        col_widths_cm=[0.85, 2.55, 1.55, 2.05, 1.75, 2.0, 3.0, 2.75],
        alignments=[
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
        ],
        font_size=7.9,
        cell_pad=(20, 20, 40, 40),
    )

    add_body(
        doc,
        [
            ("Nhận xét kết quả: ", True),
            "Toàn bộ 954/954 document trong MongoDB đều đã được gán cụm (0 giá trị null). Cụm 1 (Tầm trung - Đa năng) chiếm tỷ trọng lớn nhất với 485 mẫu (50,8%), cấu hình cân bằng (RAM 7,25 GB, pin 4.860 mAh, camera 64,6 MP). Cụm 0 (Phổ thông - Giá rẻ) gồm 318 mẫu (33,3%), giá TB 3,76 triệu VNĐ. Đáng chú ý, Cụm 3 (Cao cấp - Flagship, giá TB 32,49 triệu VNĐ) lại có RAM TB (7,46 GB), pin TB (4.041 mAh) và camera TB (35,59 MP) thấp hơn Cụm 2 (Cận cao cấp - Hiệu năng cao, giá TB 19,47 triệu VNĐ: RAM 12,45 GB, pin 4.854 mAh, camera 71,77 MP) vì ",
            (f"Apple chiếm {facts['c3_apple']}/{facts['c3_total']} mẫu (46,0%) ở Cụm 3", True),
            ": các dòng iPhone tối ưu hệ điều hành iOS thay vì chạy đua thông số dung lượng RAM, pin mAh hay số MP camera như các hãng Android ở Cụm 2.",
        ],
        space_after=2.0,
        line=1.12,
        size_pt=10.3,
    )

    add_body(
        doc,
        [
            ("Kết quả triển khai giao diện Web Demo (Streamlit): ", True),
            "Nhóm đã xây dựng ứng dụng ",
            ("app.py", False, False, True),
            " (khởi chạy bằng ",
            ("start_web.bat", False, False, True),
            " tại ",
            ("http://localhost:8501", False, False, True),
            ") kết nối trực tiếp MongoDB ",
            ("bigdata_phones", False, False, True),
            " với 4 tab chức năng:",
        ],
        space_after=1.0,
        line=1.12,
        size_pt=10.3,
    )
    add_dash_item(doc, "Tab 1 (Tổng quan & Biểu đồ): ", "4 thẻ KPI đọc bằng MongoDB Aggregation, bảng tổng hợp 4 cụm, biểu đồ phân cụm tương tác kèm tâm cụm, đường hội tụ SSE và Top 8 hãng.", space_after=0.9, line=1.10, size_pt=10.1)
    add_dash_item(doc, "Tab 2 (Tra cứu dữ liệu MongoDB): ", "Lọc trực tiếp theo phân khúc, hãng, khoảng giá, tìm kiếm tên/mã máy và nút tải kết quả CSV (utf-8-sig).", space_after=0.9, line=1.10, size_pt=10.1)
    add_dash_item(doc, "Tab 3 (Dự đoán phân khúc máy mới): ", "Nhập Giá, RAM, ROM, Pin, Camera -> chuẩn hóa theo scaler_params.json, tính khoảng cách Euclid tới 4 tâm cụm trong cluster_metadata, hiển thị phân khúc dự đoán và gợi ý Top 5 máy tương tự nhất.", space_after=0.9, line=1.10, size_pt=10.1)
    add_dash_item(doc, "Tab 4 (Kiến trúc & Thông số Hadoop): ", "Hiển thị K = 4, 20 vòng lặp, Final SSE = 47.059459, Silhouette Score = 0.3391, sơ đồ pipeline, bảng tâm cụm gốc/chuẩn hóa và 5 biểu đồ 300 DPI.", space_after=1.5, line=1.10, size_pt=10.1)

    add_h1(doc, "7. Kết luận ngắn và kế hoạch tiếp theo", space_before=4, space_after=2)
    add_body(
        doc,
        "Nhóm 9 đã hoàn thiện trọn vẹn quy trình từ chọn và làm sạch bộ dữ liệu (980 -> 954 mẫu), cài đặt và lưu trữ trên MongoDB 9.0, ghi chép đầy đủ nhật ký 7 lỗi thực tế và cách khắc phục, triển khai chi tiết từng bước thuật toán K-Means trên Hadoop MapReduce (Java 11), đến xuất báo cáo và xây dựng Web Demo tương tác. Các bước tiếp theo trước buổi bảo vệ chính thức gồm: mở rộng kiểm thử giao diện Streamlit từ đề xuất của các thành viên nhóm, hoàn thiện slide thuyết trình và rà soát đối chiếu số liệu lần cuối.",
        space_after=1.0,
        line=1.12,
        size_pt=10.3,
    )

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUTPUT_DOCX))
    print(f"SAVED: {OUTPUT_DOCX} ({OUTPUT_DOCX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_demo_report(load_facts())
