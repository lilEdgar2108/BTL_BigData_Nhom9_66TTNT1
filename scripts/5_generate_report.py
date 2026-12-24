import io
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from pymongo import MongoClient
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CHARTS_DIR = BASE_DIR / "charts"
REPORT_DIR = BASE_DIR / "BaoCaoBTL"
LOGO_PATH = REPORT_DIR / "logo-small.png"
OUTPUT_DOCX = REPORT_DIR / "BaoCao_BTL_Nhom09_MongoDB_KMeans.docx"

RAW_CSV = DATA_DIR / "smartphones_raw.csv"
NORM_TXT = DATA_DIR / "phones_normalized.txt"
SCALER_JSON = DATA_DIR / "scaler_params.json"
SUMMARY_JSON = DATA_DIR / "cluster_summary.json"
HISTORY_CSV = DATA_DIR / "kmeans_history.csv"

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "bigdata_phones"

# Palette (TLU-inspired academic navy & slate)
NAVY_HEX = "1B365D"
TEAL_HEX = "2A9D8F"
LIGHT_BG = "F4F7FA"
BORDER_HEX = "CBD5E1"
CODE_BG = "F8FAFC"
NAVY_RGB = RGBColor(0x1B, 0x36, 0x5D)
DARK_RGB = RGBColor(0x1E, 0x29, 0x3B)
MUTED_RGB = RGBColor(0x47, 0x55, 0x69)
WHITE_RGB = RGBColor(0xFF, 0xFF, 0xFF)

FONT_MAIN = "Times New Roman"
FONT_CODE = "Consolas"

# Will be updated after first render verification to exact printed page numbers
TOC_PAGES = {
    "P1": "1",
    "1.1": "1",
    "1.2": "2",
    "P2": "2",
    "2.1": "2",
    "2.2": "2",
    "2.3": "3",
    "P3": "4",
    "3.1": "4",
    "3.2": "4",
    "3.3": "5",
    "3.4": "5",
    "P4": "6",
    "4.1": "6",
    "4.2": "7",
    "4.3": "7",
    "4.4": "8",
    "TLTK": "8",
}


# ----------------------------------------------------------------------
# XML / Styling Helpers
# ----------------------------------------------------------------------
def set_run_font(run, name=FONT_MAIN, size_pt=12, bold=False, italic=False, color=DARK_RGB):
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
    if color is not None:
        run.font.color.rgb = color


def set_paragraph_spacing(p, before=0, after=3, line=1.22, align=WD_ALIGN_PARAGRAPH.JUSTIFY, keep_with_next=False):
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
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def set_cell_margins(cell, top=55, bottom=55, left=85, right=85):
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:tcMar")):
        tc_pr.remove(old)
    tc_mar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tc_pr.append(tc_mar)


def set_cell_width_cm(cell, width_cm):
    cell.width = Cm(width_cm)
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:tcW")):
        tc_pr.remove(old)
    tc_w = parse_xml(f'<w:tcW {nsdecls("w")} w:w="{int(round(width_cm * 567))}" w:type="dxa"/>')
    tc_pr.append(tc_w)


def set_table_borders(table, color=BORDER_HEX, sz="4", val="single", inner=True):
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
        inside = f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/><w:insideV w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>' if inner else '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
        xml = (
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'{inside}</w:tblBorders>'
        )
    tbl_pr.append(parse_xml(xml))


def set_row_cant_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def set_row_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))


def set_table_fixed_layout(table, total_cm=16.0, col_widths_cm=None):
    tbl_pr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        for old in tbl_pr.findall(qn(tag)):
            tbl_pr.remove(old)
    tbl_pr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{int(round(total_cm * 567))}" w:type="dxa"/>'))
    tbl_pr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))
    if col_widths_cm:
        for old in table._tbl.findall(qn("w:tblGrid")):
            table._tbl.remove(old)
        grid_xml = f'<w:tblGrid {nsdecls("w")}>' + "".join(
            f'<w:gridCol w:w="{int(round(w * 567))}"/>' for w in col_widths_cm
        ) + "</w:tblGrid>"
        tbl_pr.addnext(parse_xml(grid_xml))


def set_page_border_cover(section):
    sect_pr = section._sectPr
    for old in sect_pr.findall(qn("w:pgBorders")):
        sect_pr.remove(old)
    pg_borders = parse_xml(
        f'<w:pgBorders {nsdecls("w")} w:offsetFrom="page">'
        f'<w:top w:val="double" w:sz="12" w:space="24" w:color="{NAVY_HEX}"/>'
        f'<w:left w:val="double" w:sz="12" w:space="24" w:color="{NAVY_HEX}"/>'
        f'<w:bottom w:val="double" w:sz="12" w:space="24" w:color="{NAVY_HEX}"/>'
        f'<w:right w:val="double" w:sz="12" w:space="24" w:color="{NAVY_HEX}"/>'
        '</w:pgBorders>'
    )
    sect_pr.append(pg_borders)


def remove_page_borders(section):
    sect_pr = section._sectPr
    for old in sect_pr.findall(qn("w:pgBorders")):
        sect_pr.remove(old)
    pg_borders = parse_xml(
        f'<w:pgBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:left w:val="none"/>'
        '<w:bottom w:val="none"/><w:right w:val="none"/>'
        '</w:pgBorders>'
    )
    sect_pr.append(pg_borders)


def add_page_number_footer(section):
    sect_pr = section._sectPr
    for old in sect_pr.findall(qn("w:pgNumType")):
        sect_pr.remove(old)
    sect_pr.append(parse_xml(f'<w:pgNumType {nsdecls("w")} w:fmt="decimal" w:start="1"/>'))

    # Keep cover section and content section continuous on next page without forced blank even page
    section.different_first_page_header_footer = False
    section.footer_distance = Cm(0.5)
    section.header_distance = Cm(0.5)
    header = section.header
    header.is_linked_to_previous = False
    for p in header.paragraphs:
        p.clear()

    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.clear()
    set_paragraph_spacing(p, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    r_begin = p.add_run()
    set_run_font(r_begin, size_pt=11, color=DARK_RGB)
    r_begin._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>'))
    r_instr = p.add_run()
    set_run_font(r_instr, size_pt=11, color=DARK_RGB)
    r_instr._r.append(parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>'))
    r_sep = p.add_run()
    set_run_font(r_sep, size_pt=11, color=DARK_RGB)
    r_sep._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>'))
    r_val = p.add_run("1")
    set_run_font(r_val, size_pt=11, color=DARK_RGB)
    r_end = p.add_run()
    set_run_font(r_end, size_pt=11, color=DARK_RGB)
    r_end._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>'))


# ----------------------------------------------------------------------
# Content Building Helpers
# ----------------------------------------------------------------------
def add_h1(doc, text, space_before=10, space_after=4):
    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=space_before, after=space_after, line=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, keep_with_next=True)
    # Subtle bottom rule under H1
    p_pr = p._p.get_or_add_pPr()
    p_pr.append(parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="{NAVY_HEX}"/></w:pBdr>'))
    r = p.add_run(text)
    set_run_font(r, size_pt=13, bold=True, color=NAVY_RGB)
    return p


def add_h2(doc, text, space_before=7, space_after=2.5):
    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=space_before, after=space_after, line=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, keep_with_next=True)
    r = p.add_run(text)
    set_run_font(r, size_pt=11.5, bold=True, color=NAVY_RGB)
    return p


def add_body(doc, segments, space_before=0, space_after=2.5, line=1.18, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    """segments: str or list of (text, bold, italic, is_code) tuples."""
    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=space_before, after=space_after, line=line, align=align)
    if isinstance(segments, str):
        r = p.add_run(segments)
        set_run_font(r, size_pt=11, color=DARK_RGB)
    else:
        for seg in segments:
            if isinstance(seg, str):
                r = p.add_run(seg)
                set_run_font(r, size_pt=11, color=DARK_RGB)
            else:
                txt = seg[0]
                b = seg[1] if len(seg) > 1 else False
                it = seg[2] if len(seg) > 2 else False
                is_code = seg[3] if len(seg) > 3 else False
                r = p.add_run(txt)
                if is_code:
                    set_run_font(r, name=FONT_CODE, size_pt=9.2, bold=b, italic=it, color=NAVY_RGB)
                else:
                    set_run_font(r, name=FONT_MAIN, size_pt=11, bold=b, italic=it, color=DARK_RGB)
    return p


def add_bullet(doc, lead_bold, rest_text, space_after=1.8, line=1.16, size_pt=10.8):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(0.55)
    pf.first_line_indent = Cm(-0.32)
    set_paragraph_spacing(p, before=0, after=space_after, line=line, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    rb = p.add_run("•  ")
    set_run_font(rb, size_pt=size_pt, bold=True, color=NAVY_RGB)
    if lead_bold:
        rl = p.add_run(lead_bold)
        set_run_font(rl, size_pt=size_pt, bold=True, color=DARK_RGB)
    if isinstance(rest_text, str):
        rr = p.add_run(rest_text)
        set_run_font(rr, size_pt=size_pt, color=DARK_RGB)
    else:
        for seg in rest_text:
            if isinstance(seg, str):
                rr = p.add_run(seg)
                set_run_font(rr, size_pt=size_pt, color=DARK_RGB)
            else:
                txt = seg[0]
                b = seg[1] if len(seg) > 1 else False
                it = seg[2] if len(seg) > 2 else False
                is_code = seg[3] if len(seg) > 3 else False
                rr = p.add_run(txt)
                if is_code:
                    set_run_font(rr, name=FONT_CODE, size_pt=9.0, bold=b, italic=it, color=NAVY_RGB)
                else:
                    set_run_font(rr, size_pt=size_pt, bold=b, italic=it, color=DARK_RGB)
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
    set_run_font(r, size_pt=9.8, italic=True, color=MUTED_RGB)
    return p


def add_code_box(doc, code_text, title=None):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, 16.0, [16.0])
    cell = tbl.cell(0, 0)
    set_cell_width_cm(cell, 16.0)
    set_cell_shading(cell, CODE_BG)
    set_cell_margins(cell, top=55, bottom=55, left=120, right=100)
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_pr.append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
            f'<w:left w:val="single" w:sz="18" w:space="0" w:color="{NAVY_HEX}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
            '</w:tcBorders>'
        )
    )
    set_row_cant_split(tbl.rows[0])
    p = cell.paragraphs[0]
    set_paragraph_spacing(p, before=0, after=0, line=1.08, align=WD_ALIGN_PARAGRAPH.LEFT)
    if title:
        rt = p.add_run(title + "\n")
        set_run_font(rt, name=FONT_MAIN, size_pt=8.8, bold=True, italic=True, color=NAVY_RGB)
    rc = p.add_run(code_text)
    set_run_font(rc, name=FONT_CODE, size_pt=8.1, color=DARK_RGB)
    # tiny spacer paragraph after box
    sp = doc.add_paragraph()
    set_paragraph_spacing(sp, before=0, after=2.0, line=1.0)


def add_styled_table(doc, headers, rows, col_widths_cm, alignments=None, font_size=9.2, cell_pad=(42, 42, 65, 65), add_spacer=True):
    total_w = sum(col_widths_cm)
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, total_w, col_widths_cm)
    set_table_borders(tbl, color=BORDER_HEX, sz="4", val="single", inner=True)

    # Header row
    hdr_row = tbl.rows[0]
    set_row_header(hdr_row)
    set_row_cant_split(hdr_row)
    for j, (h_text, w_cm) in enumerate(zip(headers, col_widths_cm)):
        cell = hdr_row.cells[j]
        set_cell_width_cm(cell, w_cm)
        set_cell_shading(cell, NAVY_HEX)
        set_cell_margins(cell, *cell_pad)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        set_paragraph_spacing(p, before=0, after=0, line=1.05, align=WD_ALIGN_PARAGRAPH.CENTER)
        r = p.add_run(h_text)
        set_run_font(r, size_pt=font_size, bold=True, color=WHITE_RGB)

    # Data rows
    for i, row_data in enumerate(rows):
        row = tbl.rows[i + 1]
        set_row_cant_split(row)
        bg = LIGHT_BG if i % 2 == 1 else "FFFFFF"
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
                txt, is_b = val[0], val[1]
                r = p.add_run(str(txt))
                set_run_font(r, size_pt=font_size, bold=is_b, color=DARK_RGB)
            else:
                r = p.add_run(str(val))
                set_run_font(r, size_pt=font_size, color=DARK_RGB)

    if add_spacer:
        sp = doc.add_paragraph()
        set_paragraph_spacing(sp, before=0, after=2.0, line=1.0)
    return tbl


def add_omml_equation(doc, omml_inner_xml, eq_label):
    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, 16.0, [14.0, 2.0])
    set_table_borders(tbl, val="none")
    set_row_cant_split(tbl.rows[0])

    c_eq = tbl.cell(0, 0)
    c_lbl = tbl.cell(0, 1)
    set_cell_width_cm(c_eq, 14.0)
    set_cell_width_cm(c_lbl, 2.0)
    set_cell_margins(c_eq, top=25, bottom=25, left=40, right=40)
    set_cell_margins(c_lbl, top=25, bottom=25, left=20, right=20)
    c_eq.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    c_lbl.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    p_eq = c_eq.paragraphs[0]
    set_paragraph_spacing(p_eq, before=0, after=0, line=1.1, align=WD_ALIGN_PARAGRAPH.CENTER)
    omml_xml = (
        '<m:oMathPara xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<m:oMath>{omml_inner_xml}</m:oMath></m:oMathPara>'
    )
    p_eq._p.append(parse_xml(omml_xml))

    p_lbl = c_lbl.paragraphs[0]
    set_paragraph_spacing(p_lbl, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.RIGHT)
    r = p_lbl.add_run(eq_label)
    set_run_font(r, size_pt=10.5, italic=False, color=DARK_RGB)


def add_image_pair(doc, left_path, left_cap, right_path, right_cap, width_cm=7.75):
    tbl = doc.add_table(rows=2, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, 16.0, [8.0, 8.0])
    set_table_borders(tbl, val="none")
    set_row_cant_split(tbl.rows[0])
    set_row_cant_split(tbl.rows[1])

    for col_idx, img_path in enumerate((left_path, right_path)):
        c_img = tbl.cell(0, col_idx)
        set_cell_width_cm(c_img, 8.0)
        set_cell_margins(c_img, top=15, bottom=10, left=25, right=25)
        c_img.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = c_img.paragraphs[0]
        set_paragraph_spacing(p, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_with_next=True)
        p.add_run().add_picture(str(img_path), width=Cm(width_cm))

    for col_idx, cap_text in enumerate((left_cap, right_cap)):
        c_cap = tbl.cell(1, col_idx)
        set_cell_width_cm(c_cap, 8.0)
        set_cell_margins(c_cap, top=0, bottom=25, left=25, right=25)
        p = c_cap.paragraphs[0]
        set_paragraph_spacing(p, before=1, after=1, line=1.05, align=WD_ALIGN_PARAGRAPH.CENTER)
        r = p.add_run(cap_text)
        set_run_font(r, size_pt=9.2, italic=True, color=MUTED_RGB)


def build_architecture_diagram() -> io.BytesIO:
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Segoe UI", "Arial", "DejaVu Sans"]

    fig, ax = plt.subplots(figsize=(11.2, 2.75))
    ax.set_xlim(0, 11.2)
    ax.set_ylim(0, 2.75)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    boxes = [
        (0.15, 0.85, 1.55, 1.32, "#F1F5F9", "#475569", "1. Dữ liệu gốc", "smartphones_\ncleaned_v6.csv\n(980 dòng)"),
        (1.98, 0.85, 1.55, 1.32, "#EFF6FF", "#1D4ED8", "2. Tiền xử lý", "1_import_to_\nmongo.py\n(lọc → 954 mẫu)"),
        (3.81, 0.85, 1.55, 1.32, "#ECFDF5", "#047857", "3. MongoDB", "bigdata_phones\n.smartphones\n(6 Indexes)"),
        (5.64, 0.85, 1.55, 1.32, "#ECFEFF", "#0E7490", "4. HDFS Input", "Min-Max [0, 1]\n/phone-input/\n954×5 số thực"),
        (7.47, 0.85, 1.65, 1.32, "#FFFBEB", "#B45309", "5. MapReduce", "K-Means Java 11\nK=4, 20 vòng\n/phone-kmeans"),
        (9.40, 0.85, 1.65, 1.32, "#FEF2F2", "#B91C1C", "6. Khai thác", "Cập nhật DB +\n5 biểu đồ PNG\n& Web Streamlit"),
    ]

    for x, y, w, h, fc, ec, title, desc in boxes:
        rect = mpatches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.04,rounding_size=0.14",
            facecolor=fc,
            edgecolor=ec,
            linewidth=1.8,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 0.25, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color=ec)
        ax.plot([x + 0.14, x + w - 0.14], [y + h - 0.44, y + h - 0.44], color=ec, lw=0.8, alpha=0.55)
        ax.text(x + w / 2, y + 0.43, desc, ha="center", va="center", fontsize=7.6, color="#1E293B", linespacing=1.3)

    # Forward arrows
    for i in range(len(boxes) - 1):
        x1 = boxes[i][0] + boxes[i][2] + 0.05
        x2 = boxes[i + 1][0] - 0.05
        ym = 1.51
        ax.annotate("", xy=(x2, ym), xytext=(x1, ym), arrowprops=dict(arrowstyle="-|>", color="#334155", lw=1.6, mutation_scale=13))

    # Clean orthogonal feedback arrow BELOW all boxes (never overlaps text!)
    y_bot = 0.79
    y_line = 0.42
    x_start = 8.295
    x_end = 4.585
    ax.plot([x_start, x_start, x_end], [y_bot, y_line, y_line], color="#047857", lw=1.45, ls="--")
    ax.annotate("", xy=(x_end, y_bot), xytext=(x_end, y_line), arrowprops=dict(arrowstyle="-|>", color="#047857", lw=1.45, ls="--", mutation_scale=13))
    ax.text((x_start + x_end) / 2, 0.20, "3_hdfs_to_mongo.py: Ghi ngược cluster_id, segment_name, cluster_metadata", ha="center", va="center", fontsize=7.6, color="#065F46", style="italic")

    ax.text(5.6, 2.48, "LUỒNG XỬ LÝ DỮ LIỆU ĐẦU-CUỐI TRÊN HỆ THỐNG BIG DATA (100% THUẦN WINDOWS)", ha="center", va="center", fontsize=9.8, fontweight="bold", color="#1B365D")

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


# ----------------------------------------------------------------------
# Load Real Project Data
# ----------------------------------------------------------------------
def load_project_facts() -> dict:
    scaler = json.loads(SCALER_JSON.read_text(encoding="utf-8"))
    summary = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
    history_df = pd.read_csv(HISTORY_CSV)
    raw_df = pd.read_csv(RAW_CSV)

    X = np.loadtxt(NORM_TXT, delimiter=",", dtype=np.float64)
    km_sk = KMeans(n_clusters=4, random_state=42, n_init=20).fit(X)
    sk_sse = float(km_sk.inertia_)
    sk_sil = float(silhouette_score(X, km_sk.labels_))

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
        top5_brands = list(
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
        "clean_count": int(summary["num_records"]),
        "dropped_count": len(raw_df) - int(summary["num_records"]),
        "scaler": scaler,
        "summary": summary,
        "history_df": history_df,
        "indexes": indexes,
        "sp0001": sp0001,
        "stats": stats,
        "top5_brands": top5_brands,
        "sk_sse": sk_sse,
        "sk_sil": sk_sil,
        "c3_apple": c3_apple,
        "c3_total": c3_total,
    }


# ----------------------------------------------------------------------
# Build Sections
# ----------------------------------------------------------------------
def build_cover_page(doc):
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.5)
    sec.bottom_margin = Cm(2.5)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(2.0)
    sec.header_distance = Cm(0.5)
    sec.footer_distance = Cm(0.5)
    set_page_border_cover(sec)
    # Set cover page number to 0 (even) so content section starting at 1 (odd)
    # never triggers an automatic blank even page in LibreOffice / Word duplex render
    sec._sectPr.append(parse_xml(f'<w:pgNumType {nsdecls("w")} w:fmt="decimal" w:start="0"/>'))

    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=8, after=4, line=1.2, align=WD_ALIGN_PARAGRAPH.CENTER)
    r = p.add_run("TRƯỜNG ĐẠI HỌC THỦY LỢI\nKHOA CÔNG NGHỆ THÔNG TIN")
    set_run_font(r, size_pt=14, bold=True, color=NAVY_RGB)

    # Small decorative rule
    p_rule = doc.add_paragraph()
    set_paragraph_spacing(p_rule, before=0, after=18, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    r_rule = p_rule.add_run("———————————")
    set_run_font(r_rule, size_pt=11, bold=True, color=NAVY_RGB)

    # TLU Logo
    if LOGO_PATH.exists():
        p_logo = doc.add_paragraph()
        set_paragraph_spacing(p_logo, before=6, after=22, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
        p_logo.add_run().add_picture(str(LOGO_PATH), width=Cm(2.9))

    p_type = doc.add_paragraph()
    set_paragraph_spacing(p_type, before=6, after=6, line=1.25, align=WD_ALIGN_PARAGRAPH.CENTER)
    r_type = p_type.add_run("BÁO CÁO BÀI TẬP LỚN MÔN HỌC")
    set_run_font(r_type, size_pt=14, bold=True, color=DARK_RGB)

    p_subj = doc.add_paragraph()
    set_paragraph_spacing(p_subj, before=2, after=26, line=1.2, align=WD_ALIGN_PARAGRAPH.CENTER)
    r_subj = p_subj.add_run("QUẢN LÝ DỮ LIỆU LỚN")
    set_run_font(r_subj, size_pt=15.5, bold=True, color=NAVY_RGB)

    p_dt = doc.add_paragraph()
    set_paragraph_spacing(p_dt, before=6, after=6, line=1.2, align=WD_ALIGN_PARAGRAPH.CENTER)
    r_dt = p_dt.add_run("ĐỀ TÀI:")
    set_run_font(r_dt, size_pt=14, bold=True, color=DARK_RGB)

    p_title = doc.add_paragraph()
    set_paragraph_spacing(p_title, before=4, after=28, line=1.32, align=WD_ALIGN_PARAGRAPH.CENTER)
    r_title = p_title.add_run(
        "LƯU TRỮ DỮ LIỆU ĐIỆN THOẠI DI ĐỘNG TRÊN MONGODB VÀ ỨNG DỤNG "
        "THUẬT TOÁN K-MEANS VỚI MÔ HÌNH MAPREDUCE ĐỂ PHÂN CỤM PHÂN KHÚC GIÁ"
    )
    set_run_font(r_title, size_pt=16, bold=True, color=NAVY_RGB)

    # Team info table (borderless, clean alignment)
    tbl = doc.add_table(rows=5, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, 15.0, [6.2, 8.8])
    set_table_borders(tbl, val="none")

    info_rows = [
        ("Nhóm sinh viên thực hiện:", "NHÓM 9 (66TTNT1)", True),
        ("Thành viên nhóm:", "1. Nguyễn Ngọc Thành – 2451261059", False),
        ("", "2. Đỗ Hải Anh – 2451260969", False),
        ("", "3. Vũ Đức Hải Nam – 2451261036", False),
        ("Giảng viên hướng dẫn:", "Phương Thảo", True),
    ]
    for idx, (k, v, val_bold) in enumerate(info_rows):
        row = tbl.rows[idx]
        set_row_cant_split(row)
        c0, c1 = row.cells[0], row.cells[1]
        set_cell_width_cm(c0, 6.2)
        set_cell_width_cm(c1, 8.8)
        pad_top = 100 if idx == 4 else 45
        set_cell_margins(c0, top=pad_top, bottom=35, left=60, right=30)
        set_cell_margins(c1, top=pad_top, bottom=35, left=30, right=40)
        p0 = c0.paragraphs[0]
        set_paragraph_spacing(p0, before=0, after=0, line=1.18, align=WD_ALIGN_PARAGRAPH.LEFT)
        r0 = p0.add_run(k)
        set_run_font(r0, size_pt=12.5, bold=bool(k), color=DARK_RGB)
        p1 = c1.paragraphs[0]
        set_paragraph_spacing(p1, before=0, after=0, line=1.18, align=WD_ALIGN_PARAGRAPH.LEFT)
        r1 = p1.add_run(v)
        set_run_font(r1, size_pt=12.5, bold=val_bold, color=NAVY_RGB if val_bold else DARK_RGB)

    p_year = doc.add_paragraph()
    set_paragraph_spacing(p_year, before=48, after=0, line=1.15, align=WD_ALIGN_PARAGRAPH.CENTER)
    r_year = p_year.add_run("Hà Nội, 2026")
    set_run_font(r_year, size_pt=14, bold=True, color=DARK_RGB)
    return p_year


def build_toc(doc):
    p_hdr = doc.add_paragraph()
    set_paragraph_spacing(p_hdr, before=0, after=4, line=1.15, align=WD_ALIGN_PARAGRAPH.CENTER, keep_with_next=True)
    r_hdr = p_hdr.add_run("MỤC LỤC")
    set_run_font(r_hdr, size_pt=13, bold=True, color=NAVY_RGB)

    entries = [
        ("PHẦN 1. LỰA CHỌN BỘ DỮ LIỆU VÀ HỆ QUẢN TRỊ CSDL", TOC_PAGES["P1"], True),
        ("    1.1. Đặt vấn đề và lựa chọn bộ dữ liệu", TOC_PAGES["1.1"], False),
        ("    1.2. Lựa chọn Hệ quản trị CSDL MongoDB", TOC_PAGES["1.2"], False),
        ("PHẦN 2. CÀI ĐẶT, LƯU TRỮ TRÊN MONGODB VÀ NHẬT KÝ XỬ LÝ LỖI", TOC_PAGES["P2"], True),
        ("    2.1. Cài đặt môi trường thuần Windows", TOC_PAGES["2.1"], False),
        ("    2.2. Thiết kế lưu trữ trong MongoDB", TOC_PAGES["2.2"], False),
        ("    2.3. Các lỗi gặp phải và cách khắc phục", TOC_PAGES["2.3"], False),
        ("PHẦN 3. THUẬT TOÁN K-MEANS TRÊN MÔ HÌNH MAPREDUCE", TOC_PAGES["P3"], True),
        ("    3.1. Kiến trúc tổng thể hệ thống", TOC_PAGES["3.1"], False),
        ("    3.2. Chuẩn hóa dữ liệu đầu vào", TOC_PAGES["3.2"], False),
        ("    3.3. Các bước của thuật toán K-Means tuần tự", TOC_PAGES["3.3"], False),
        ("    3.4. Triển khai K-Means bằng mô hình MapReduce trên Hadoop", TOC_PAGES["3.4"], False),
        ("PHẦN 4. KẾT QUẢ THỰC NGHIỆM, ĐÁNH GIÁ VÀ KẾT LUẬN", TOC_PAGES["P4"], True),
        ("    4.1. Kết quả chạy và đánh giá hội tụ", TOC_PAGES["4.1"], False),
        ("    4.2. Phân tích 4 phân khúc điện thoại đọc từ MongoDB", TOC_PAGES["4.2"], False),
        ("    4.3. Minh họa ứng dụng Web Demo (Streamlit)", TOC_PAGES["4.3"], False),
        ("    4.4. Kết luận, hạn chế, hướng phát triển và phân công công việc", TOC_PAGES["4.4"], False),
        ("TÀI LIỆU THAM KHẢO", TOC_PAGES["TLTK"], True),
    ]
    tbl = doc.add_table(rows=len(entries), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed_layout(tbl, 16.0, [14.7, 1.3])
    set_table_borders(tbl, val="none")
    for idx, (label, pg, is_main) in enumerate(entries):
        row = tbl.rows[idx]
        set_row_cant_split(row)
        c0, c1 = row.cells[0], row.cells[1]
        set_cell_width_cm(c0, 14.7)
        set_cell_width_cm(c1, 1.3)
        set_cell_margins(c0, top=14, bottom=14, left=30, right=20)
        set_cell_margins(c1, top=14, bottom=14, left=10, right=30)
        # subtle dot bottom line
        for cell in (c0, c1):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_pr.append(parse_xml(f'<w:tcBorders {nsdecls("w")}><w:bottom w:val="dotted" w:sz="4" w:space="0" w:color="CBD5E1"/></w:tcBorders>'))
        p0 = c0.paragraphs[0]
        set_paragraph_spacing(p0, before=0, after=0, line=1.05, align=WD_ALIGN_PARAGRAPH.LEFT)
        r0 = p0.add_run(label)
        set_run_font(r0, size_pt=9.6 if is_main else 9.3, bold=is_main, color=NAVY_RGB if is_main else DARK_RGB)
        p1 = c1.paragraphs[0]
        set_paragraph_spacing(p1, before=0, after=0, line=1.05, align=WD_ALIGN_PARAGRAPH.RIGHT)
        r1 = p1.add_run(pg)
        set_run_font(r1, size_pt=9.5, bold=is_main, color=DARK_RGB)

    sp = doc.add_paragraph()
    set_paragraph_spacing(sp, before=0, after=2, line=1.0)


def build_report(facts: dict):
    doc = Document()
    # Set Normal base font
    normal = doc.styles["Normal"]
    normal.font.name = FONT_MAIN
    normal.font.size = Pt(11)

    # 1. Cover page (Section 1)
    p_cover_last = build_cover_page(doc)

    # 2. Content Section (Section 2 - starts at page 1, no border, no header)
    sec2 = doc.add_section(WD_SECTION.NEW_PAGE)
    # Move sec1 sectPr into p_cover_last to avoid an extra empty paragraph on cover page
    sec2_break_p = p_cover_last._p.getnext()
    if sec2_break_p is not None and sec2_break_p.tag == qn("w:p"):
        old_ppr = sec2_break_p.find(qn("w:pPr"))
        if old_ppr is not None:
            moved_sect = old_ppr.find(qn("w:sectPr"))
            if moved_sect is not None:
                old_ppr.remove(moved_sect)
                p_cover_last._p.get_or_add_pPr().append(moved_sect)
                sec2_break_p.getparent().remove(sec2_break_p)
    sec2.page_width = Cm(21.0)
    sec2.page_height = Cm(29.7)
    sec2.top_margin = Cm(2.5)
    sec2.bottom_margin = Cm(2.5)
    sec2.left_margin = Cm(3.0)
    sec2.right_margin = Cm(2.0)
    remove_page_borders(sec2)
    add_page_number_footer(sec2)

    # TOC at top of page 1
    build_toc(doc)

    st = facts["stats"]
    summary = facts["summary"]
    clusters = sorted(summary["clusters"], key=lambda c: c["cluster_id"])
    top5_str = ", ".join(f"{b['_id']} ({b['count']} mẫu)" for b in facts["top5_brands"])

    # ==================================================================
    # PHẦN 1
    # ==================================================================
    add_h1(doc, "PHẦN 1. LỰA CHỌN BỘ DỮ LIỆU VÀ HỆ QUẢN TRỊ CSDL", space_before=6, space_after=4)

    add_h2(doc, "1.1. Đặt vấn đề và lựa chọn bộ dữ liệu")
    add_body(
        doc,
        [
            "Thị trường điện thoại thông minh đa dạng về hãng sản xuất, mức giá và cấu hình phần cứng. "
            "Việc phân loại sản phẩm thủ công theo giá dễ bỏ sót tương quan đa chiều giữa ",
            ("giá bán, RAM, bộ nhớ trong, dung lượng pin và độ phân giải camera", True),
            ". Do đó, nhóm xây dựng hệ thống lưu trữ dữ liệu trên MongoDB và áp dụng thuật toán phân cụm ",
            ("K-Means trên mô hình Hadoop MapReduce (Java 11)", True),
            " để tự động nhóm sản phẩm thành các phân khúc khách quan, phục vụ tra cứu và dự đoán máy mới.",
        ],
    )
    add_body(
        doc,
        [
            "Nguồn dữ liệu sử dụng là tập ",
            ("smartphones_cleaned_v6.csv", False, False, True),
            f" (lưu tại ",
            ("data/smartphones_raw.csv", False, False, True),
            f") gồm ",
            (f"{facts['raw_count']} dòng gốc", True),
            ". Nhóm viết script ",
            ("scripts/1_import_to_mongo.py", False, False, True),
            " để quy đổi giá từ INR sang VNĐ theo tỷ giá ",
            ("1 INR = 300 VNĐ", True),
            f", loại các bản ghi thiếu hoặc ngoại lai (giá ngoài [1; 60] triệu VNĐ, RAM ngoài [2; 24] GB, pin ngoài [1.500; 7.000] mAh). "
            f"Kết quả đã loại ",
            (f"{facts['dropped_count']} dòng", True),
            " (11 mẫu Apple thiếu ",
            ("battery_capacity", False, False, True),
            ", 4 mẫu siêu sang > 60 triệu VNĐ, 7 mẫu RAM 1 GB và 4 mẫu pin 8.000–22.000 mAh), giữ lại ",
            (f"{facts['clean_count']} bản ghi sạch", True),
            ". Top 5 hãng chiếm số lượng lớn nhất gồm: ",
            (top5_str, True),
            ".",
        ],
    )

    add_caption(doc, "Bảng 1.1. Thống kê 5 đặc trưng số của 954 mẫu điện thoại (đọc từ MongoDB)", is_table=True)
    add_styled_table(
        doc,
        headers=["STT", "Tên đặc trưng", "Đơn vị", "Giá trị nhỏ nhất", "Giá trị lớn nhất", "Trung bình"],
        rows=[
            ["1", "price_vnd (Giá bán)", "VNĐ", f"{st['price_min']:,.0f}", f"{st['price_max']:,.0f}", f"{st['price_avg']:,.0f}"],
            ["2", "specs.ram_gb (RAM)", "GB", f"{st['ram_min']:,.1f}", f"{st['ram_max']:,.1f}", f"{st['ram_avg']:,.2f}"],
            ["3", "specs.storage_gb (Bộ nhớ trong)", "GB", f"{st['storage_min']:,.1f}", f"{st['storage_max']:,.1f}", f"{st['storage_avg']:,.2f}"],
            ["4", "specs.battery_mah (Dung lượng pin)", "mAh", f"{st['battery_min']:,.0f}", f"{st['battery_max']:,.0f}", f"{st['battery_avg']:,.2f}"],
            ["5", "specs.camera_mp (Camera chính)", "MP", f"{st['camera_min']:,.1f}", f"{st['camera_max']:,.1f}", f"{st['camera_avg']:,.2f}"],
        ],
        col_widths_cm=[1.1, 5.2, 1.7, 2.7, 2.7, 2.6],
        alignments=[
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
        ],
        font_size=9.2,
    )

    # Explicit page break via page_break_before (never creates stray blank pages)
    h12 = add_h2(doc, "1.2. Lựa chọn Hệ quản trị CSDL MongoDB", space_before=2, space_after=2.5)
    h12.paragraph_format.page_break_before = True
    add_body(
        doc,
        "Dữ liệu điện thoại mang tính bán cấu trúc: thông số kỹ thuật lồng nhau, mỗi mẫu có tổ hợp tính năng khác nhau (5G, NFC, Fast Charging, IR Blaster) và cần bổ sung thêm trường nhãn phân cụm sau khi chạy MapReduce. "
        "Bảng 1.2 tóm tắt lý do nhóm chọn MongoDB (NoSQL hướng tài liệu) thay vì hệ quản trị CSDL quan hệ (RDBMS) truyền thống.",
    )
    add_caption(doc, "Bảng 1.2. So sánh lựa chọn MongoDB và RDBMS cho bài toán phân cụm điện thoại", is_table=True)
    add_styled_table(
        doc,
        headers=["Tiêu chí", "RDBMS truyền thống (SQL)", "MongoDB (NoSQL hướng tài liệu)"],
        rows=[
            [("Cấu trúc dữ liệu", True), "Cần tách nhiều bảng (sản phẩm, tính năng, kết quả cụm) và JOIN khi truy vấn.", "Lưu trọn 1 sản phẩm thành 1 Document JSON có object lồng nhau specs và mảng features."],
            [("Linh hoạt lược đồ", True), "Thay đổi/bổ sung cột kết quả (dist_to_centroid) phải chạy lệnh ALTER TABLE.", "Lược đồ linh hoạt, thêm trường cluster_id, segment_name trực tiếp bằng $set."],
            [("Truy vấn & tổng hợp", True), "Phụ thuộc phép JOIN nhiều bảng khi lọc kết hợp hãng, giá và phân khúc.", "Hỗ trợ sẵn Aggregation Pipeline ($group, $match, $sort) và Index tốc độ cao."],
            [("Tích hợp Big Data", True), "Thường qua JDBC/Sqoop phức tạp cho dữ liệu bán cấu trúc.", "Tích hợp tự nhiên với Python (pymongo) và định dạng JSON/CSV trung chuyển sang HDFS."],
        ],
        col_widths_cm=[3.2, 6.2, 6.6],
        alignments=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=9.0,
    )

    # ==================================================================
    # PHẦN 2
    # ==================================================================
    add_h1(doc, "PHẦN 2. CÀI ĐẶT, LƯU TRỮ TRÊN MONGODB VÀ NHẬT KÝ XỬ LÝ LỖI", space_before=8, space_after=4)

    add_h2(doc, "2.1. Cài đặt môi trường thuần Windows")
    add_body(
        doc,
        "Toàn bộ hệ thống được triển khai 100% thuần Windows 11 (không dùng WSL2 hay Docker) tại thư mục "
        "C:\\PhanCumDienThoai_BigData_BTLNhom9 để dễ dàng sao chép và trình diễn trên laptop Windows của các thành viên khác. "
        "Các thành phần đã cài đặt và kiểm tra hoạt động:",
    )
    add_bullet(doc, "MongoDB 9.0 & mongosh 2.14.4: ", ["Windows Service ", ("MongoDB", False, False, True), " ở chế độ ", ("Running / Automatic", False, False, True), ", lắng nghe cổng ", ("127.0.0.1:27017", False, False, True), "; lệnh ", ("db.runCommand({ ping: 1 })", False, False, True), " trả về ", ("{ ok: 1 }", False, False, True), "."])
    add_bullet(doc, "OpenJDK 11 (Eclipse Temurin 11.0.33.1+1): ", ["Giải nén tại ", ("C:\\Java\\jdk-11", False, False, True), " (không dấu cách), khai báo biến ", ("JAVA_HOME = C:\\Java\\jdk-11", False, False, True), " và ưu tiên ở đầu User Path."])
    add_bullet(doc, "Hadoop 3.3.0: ", ["Đặt tại ", ("C:\\hadoop", False, False, True), ", khai báo ", ("HADOOP_HOME", False, False, True), " và ", ("HADOOP_MAPRED_HOME", False, False, True), " trỏ về ", ("C:\\hadoop", False, False, True), ". Bổ sung native binary Windows ", ("winutils.exe", False, False, True), " (112.640 B) và ", ("hadoop.dll", False, False, True), " (87.040 B, sao chép thêm vào ", ("C:\\Windows\\System32", False, False, True), ")."])
    add_bullet(doc, "5 file cấu hình trong C:\\hadoop\\etc\\hadoop\\: ", [
        ("core-site.xml", False, False, True), " (fs.defaultFS = hdfs://localhost:9000); ",
        ("hdfs-site.xml", False, False, True), " (dfs.replication = 1, trỏ thư mục namenode/datanode); ",
        ("yarn-site.xml", False, False, True), " (bật mapreduce_shuffle); ",
        ("mapred-site.xml", False, False, True), " (framework yarn, khai báo HADOOP_MAPRED_HOME cho AM/Map/Reduce); ",
        ("hadoop-env.cmd", False, False, True), " (set JAVA_HOME=C:\\Java\\jdk-11).",
    ])
    add_bullet(doc, "Python 3.12.10 & .venv: ", ["Môi trường ảo ", (".venv", False, False, True), " cài đủ 7 thư viện cốt lõi trong ", ("requirements.txt", False, False, True), " (pymongo 4.20.3, pandas 3.1.2, numpy 2.5.5, scikit-learn 1.10.0, matplotlib 3.11.2, seaborn 0.13.2, streamlit 1.69.0) cùng python-docx 1.2.0 phục vụ xuất báo cáo."])

    add_h2(doc, "2.2. Thiết kế lưu trữ trong MongoDB")
    add_body(
        doc,
        [
            "Cơ sở dữ liệu ",
            ("bigdata_phones", True, False, True),
            " gồm 2 collection chính: (1) ",
            ("smartphones", True, False, True),
            " lưu 954 document sản phẩm (sau Bước 5 có thêm ",
            ("cluster_id, segment_name, dist_to_centroid", False, False, True),
            "); và (2) ",
            ("cluster_metadata", True, False, True),
            " lưu document ",
            ("_id: \"latest_kmeans_run\"", False, False, True),
            " chứa siêu dữ liệu phiên chạy Hadoop (K, số vòng lặp, SSE, Silhouette Score, lịch sử hội tụ và thống kê 4 tâm cụm). Dưới đây là cấu trúc 1 Document JSON thực tế (",
            ("SP0001", True),
            ") sau khi hoàn tất phân cụm:",
        ],
    )

    sp_json = json.dumps(facts["sp0001"], ensure_ascii=False, indent=2)
    add_code_box(doc, sp_json, title="Ví dụ Document thực tế trong bigdata_phones.smartphones (SP0001):")

    add_body(
        doc,
        [
            "6 chỉ mục (Indexes) đã tạo trên ",
            ("smartphones", False, False, True),
            " để tăng tốc lọc và tra cứu: ",
            (", ".join(facts["indexes"]), False, False, True),
            " (trong đó ",
            ("idx_phone_id", False, False, True),
            " là unique index đảm bảo ánh xạ 1-1 không trùng lặp khi cập nhật kết quả từ HDFS). "
            "Minh họa câu truy vấn MongoDB Aggregation dùng để tính 4 thẻ KPI trên Web Dashboard:",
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
    add_code_box(doc, agg_code, title="Truy vấn MongoDB Aggregation thống kê theo phân khúc:")

    add_h2(doc, "2.3. Các lỗi gặp phải và cách khắc phục")
    add_body(
        doc,
        "Bảng 2.1 ghi nhận trung thực toàn bộ các lỗi kỹ thuật đã phát sinh trong quá trình cài đặt, làm sạch dữ liệu, lưu trữ MongoDB và vận hành Hadoop MapReduce trên Windows cùng giải pháp xử lý triệt để.",
    )
    add_caption(doc, "Bảng 2.1. Nhật ký các lỗi gặp phải trong quá trình thực hiện và cách khắc phục", is_table=True)
    add_styled_table(
        doc,
        headers=["STT", "Giai đoạn", "Lỗi gặp phải", "Nguyên nhân", "Cách khắc phục"],
        rows=[
            [
                "1",
                "Cài Java & biên dịch",
                "Xung đột phiên bản Java (javac mặc định dùng Java 8 thay vì Java 11).",
                "System PATH vẫn đặt Oracle JDK 8 (javapath) trước User Path chứa OpenJDK 11.",
                "Ghi cứng JAVA_HOME=C:\\Java\\jdk-11 trong hadoop-env.cmd và gọi trực tiếp C:\\Java\\jdk-11\\bin\\javac.exe trong build_and_run.ps1.",
            ],
            [
                "2",
                "Cài Hadoop trên Windows",
                "Thiếu thư viện native (ExitCodeException / UnsatisfiedLinkError: winutils, hadoop.dll).",
                "Gói Apache Hadoop 3.3.0 gốc không kèm sẵn file nhị phân Windows.",
                "Tải winutils.exe và hadoop.dll đúng nhánh hadoop-3.3.0 đặt vào C:\\hadoop\\bin\\ và sao chép hadoop.dll sang C:\\Windows\\System32\\.",
            ],
            [
                "3",
                "Cấu hình YARN MapReduce",
                "Không tìm thấy lớp MRAppMaster khi khởi chạy job MapReduce trên YARN.",
                "Thiếu khai báo biến HADOOP_MAPRED_HOME cho các tiến trình container trên Windows.",
                "Khai báo HADOOP_MAPRED_HOME=C:\\hadoop cho cả 3 thuộc tính yarn.app.mapreduce.am.env, mapreduce.map.env và mapreduce.reduce.env trong mapred-site.xml.",
            ],
            [
                "4",
                "Làm sạch & Import MongoDB",
                "26 bản ghi bị thiếu trường cốt lõi hoặc ngoại lai cực trị làm sai lệch tâm cụm.",
                "11 mẫu Apple thiếu battery_capacity; 4 máy siêu sang > 60 triệu VNĐ; 7 máy RAM 1 GB; 4 máy pin 8.000–22.000 mAh.",
                "Lọc nghiêm ngặt trong 1_import_to_mongo.py (dropna + giới hạn miền giá [1; 60] triệu, RAM [2; 24] GB, pin [1.500; 7.000] mAh), giữ lại 954 mẫu sạch.",
            ],
            [
                "5",
                "Đổi tên thư mục dự án",
                "Wrapper .exe trong .venv trỏ về đường dẫn cũ C:\\PhoneClustering_BigData.",
                "Virtualenv lưu đường dẫn tuyệt đối khi tạo ở thư mục cũ trước khi đổi tên.",
                "Dùng đường dẫn tương đối Path(__file__).resolve().parent.parent trong mọi script Python và gọi qua .venv\\Scripts\\python.exe -m ...",
            ],
            [
                "6",
                "HDFS ACL & NodeManager",
                "NameNode/DataNode báo Access is denied; NodeManager báo rwxrwxr-x thay vì rwxr-xr-x ở usercache.",
                "Dữ liệu tạo khi chạy Admin; trên Windows local account, Owner trùng Group khiến winutils cộng gộp quyền ghi vào group; NodeManager tạo lại usercache mỗi lần bật.",
                "Cấp lại ownership & Full Control cho user HAINAM\\vuhai trên C:\\hadoop\\data, C:\\tmp; bỏ DistributedCache symlink; bổ sung ToolRunner hỗ trợ -D mapreduce.framework.name=local (giữ HDFS thật) và cờ -UseYarn.",
            ],
            [
                "7",
                "Chạy job qua PowerShell 5.1",
                "NumberFormatException: For input string: \"/phone-kmeans\" khi truyền -Dmapreduce.framework.name=local.",
                "PowerShell 5.1 tự tách chuỗi không dấu ngoặc quanh dấu = và dấu chấm thành 2 đối số riêng.",
                "Truyền tách 2 token \"-D\", \"mapreduce.framework.name=local\" trong dòng lệnh và run_all.bat / build_and_run.ps1.",
            ],
        ],
        col_widths_cm=[0.85, 2.35, 3.85, 4.15, 4.8],
        alignments=[
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
        ],
        font_size=8.3,
        cell_pad=(36, 36, 52, 52),
    )

    # ==================================================================
    # PHẦN 3
    # ==================================================================
    add_h1(doc, "PHẦN 3. THUẬT TOÁN K-MEANS TRÊN MÔ HÌNH MAPREDUCE", space_before=8, space_after=4)

    add_h2(doc, "3.1. Kiến trúc tổng thể hệ thống")
    add_body(
        doc,
        "Hệ thống được thiết kế theo mô hình đường ống dữ liệu khép kín 6 giai đoạn (Hình 3.1). Dữ liệu gốc được làm sạch và nạp vào MongoDB, sau đó trích xuất 5 đặc trưng số, chuẩn hóa về đoạn [0, 1] và đẩy lên HDFS. Thuật toán K-Means viết bằng Java 11 xử lý lặp trên HDFS để tìm tâm cụm tối ưu và gán nhãn cho toàn bộ 954 máy, cuối cùng cập nhật ngược vào MongoDB để phục vụ xuất biểu đồ báo cáo và Web Dashboard tương tác.",
    )
    arch_buf = build_architecture_diagram()
    p_arch = doc.add_paragraph()
    set_paragraph_spacing(p_arch, before=2, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_with_next=True)
    p_arch.add_run().add_picture(arch_buf, width=Cm(15.8))
    add_caption(doc, "Hình 3.1. Kiến trúc tổng thể hệ thống phân cụm điện thoại MongoDB – HDFS – MapReduce – Streamlit", is_table=False)

    add_h2(doc, "3.2. Chuẩn hóa dữ liệu đầu vào")
    add_body(
        doc,
        "Trước khi đưa vào K-Means, 5 đặc trưng số có thang đo chênh lệch rất lớn (giá bán lên tới 60 triệu VNĐ trong khi RAM chỉ 2–18 GB). Nếu không chuẩn hóa, khoảng cách Euclid sẽ bị chi phối gần như hoàn toàn bởi giá bán, làm mất ý nghĩa của RAM, bộ nhớ, pin và camera. Script scripts/2_mongo_to_hdfs.py thực hiện chuẩn hóa Min-Max đưa cả 5 chiều về [0, 1]:",
    )
    # OMML Equation (3-1): x'_{ij} = (x_{ij} - min_j) / (max_j - min_j)
    eq31 = (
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
    add_omml_equation(doc, eq31, "(3-1)")
    add_body(
        doc,
        [
            "Trong đó ",
            ("xᵢⱼ", False, True),
            " là giá trị gốc của đặc trưng thứ ",
            ("j", False, True),
            " tại mẫu thứ ",
            ("i", False, True),
            "; ",
            ("minⱼ, maxⱼ", False, True),
            " được lưu lại trong ",
            ("data/scaler_params.json", False, False, True),
            " để giải chuẩn hóa tâm cụm và chuẩn hóa máy mới khi dự đoán. Dữ liệu đầu ra ",
            ("data/phones_normalized.txt", False, False, True),
            " (42.930 bytes, 954 dòng, không header/BOM, xuống dòng LF, 6 chữ số thập phân) được đẩy lên HDFS tại ",
            ("/phone-input/phones_normalized.txt", False, False, True),
            ".",
        ],
        space_after=2.5,
    )

    add_h2(doc, "3.3. Các bước của thuật toán K-Means tuần tự", space_before=4, space_after=2)
    add_bullet(doc, "Bước 1 (Khởi tạo tâm cụm): ", "Chọn K = 4 tâm ban đầu c₀, c₁, c₂, c₃. Dự án dùng K-Means++ (seed = 42) nhằm trải đều tâm khởi tạo, hạn chế rơi vào cực tiểu cục bộ.", space_after=1.0, line=1.10, size_pt=10.3)
    add_bullet(doc, "Bước 2 (Gán cụm): ", "Với mỗi điểm dữ liệu x'ᵢ ∈ [0, 1]⁵, tính khoảng cách Euclid 5 chiều tới từng tâm cụm cₖ và gán vào cụm k* có khoảng cách nhỏ nhất:", space_after=1.0, line=1.10, size_pt=10.3)
    eq32 = (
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
    add_omml_equation(doc, eq32, "(3-2)")
    add_bullet(doc, "Bước 3 (Cập nhật tâm cụm): ", "Tính tâm mới cₖᵐᵉʷ bằng trung bình cộng tọa độ của toàn bộ các điểm thuộc cụm Cₖ.", space_after=1.0, line=1.10, size_pt=10.3)
    add_bullet(doc, "Bước 4 (Đánh giá hàm mục tiêu SSE): ", "Tính tổng bình phương khoảng cách nội cụm (Sum of Squared Errors):", space_after=1.0, line=1.10, size_pt=10.3)
    eq33 = (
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
    add_omml_equation(doc, eq33, "(3-3)")
    add_bullet(doc, "Bước 5 (Điều kiện dừng): ", "Lặp lại Bước 2–4 cho đến khi độ dịch chuyển tâm lớn nhất maxₖ d(cₖᵒˡᵈ, cₖⁿᵉʷ) < ε = 0,0001 hoặc đạt tối đa 20 vòng lặp.", space_after=1.5, line=1.10, size_pt=10.3)

    add_h2(doc, "3.4. Triển khai K-Means bằng mô hình MapReduce trên Hadoop", space_before=4, space_after=2)
    add_body(
        doc,
        "Mã nguồn đặt tại mapreduce/src/kmeans/, biên dịch bằng JDK 11 thành mapreduce/kmeans.jar (18.157 bytes). Mỗi vòng lặp K-Means được thực thi như một job MapReduce hoàn chỉnh theo 7 bước:",
        space_after=1.5,
        line=1.12,
    )
    add_bullet(doc, "Bước 1 – Input: ", ["Đọc file ", ("/phone-input/phones_normalized.txt", False, False, True), " và danh sách tâm cụm hiện tại ", ("/phone-kmeans/centroids/iter_t.txt", False, False, True), " từ HDFS qua FileSystem API (không dùng DistributedCache symlink)."], space_after=1.0, line=1.09, size_pt=10.2)
    add_bullet(doc, "Bước 2 – Splitting: ", "TextInputFormat chia file theo block/dòng thành các cặp <byteOffset, line> giao cho các Mapper xử lý song song.", space_after=1.0, line=1.09, size_pt=10.2)
    add_bullet(doc, "Bước 3 – Mapping (KMeansMapper): ", "Trong setup() nạp K tâm cụm; ở map() parse vector 5 chiều, tìm cụm gần nhất k*, cộng dồn Hadoop Counter (TOTAL_POINTS, SSE_SCALED = round(d²·10⁶)) và phát cặp <k*, \"x0,x1,x2,x3,x4,1\">.", space_after=1.0, line=1.09, size_pt=10.2)
    add_bullet(doc, "Bước 4 – Combining (KMeansCombiner): ", "Cộng dồn tổng từng chiều và số đếm cục bộ ngay tại node map (giữ 10 chữ số thập phân), giảm lưu lượng shuffle từ 954 bản ghi xuống chỉ còn tối đa 4 bản ghi mỗi split.", space_after=1.0, line=1.09, size_pt=10.2)
    add_bullet(doc, "Bước 5 – Shuffling & Sorting: ", "Hadoop gom nhóm các vector tổng cục bộ có cùng khóa cluster_id và sắp tăng dần chuyển tới Reducer (setNumReduceTasks(1)).", space_after=1.0, line=1.09, size_pt=10.2)
    add_bullet(doc, "Bước 6 – Reducing (KMeansReducer): ", "Cộng tổng toàn cục cho từng cluster_id, chia cho totalCount để tính tọa độ tâm mới và ghi <cluster_id>\\t<c0..c4>\\t<count> ra HDFS /phone-kmeans/iter_<t+1>/part-r-00000.", space_after=1.0, line=1.09, size_pt=10.2)
    add_bullet(doc, "Bước 7 – Kiểm tra hội tụ & Gán nhãn cuối: ", ["KMeansDriver tính max_shift giữa tâm cũ và tâm mới, ghi lịch sử vào ", ("history.csv", False, False, True), ". Khi hội tụ, sắp xếp 4 tâm theo giá tăng dần (", ("final_centroids.txt", False, False, True), ") rồi chạy job ", ("PhoneKMeans-FinalAssign", False, False, True), " (AssignMapper + AssignReducer sắp theo byteOffset) để xuất đúng thứ tự 0..953 khớp 1-1 với SP0001..SP0954."], space_after=2.0, line=1.09, size_pt=10.2)

    add_caption(doc, "Bảng 3.1. Mô tả các lớp Java 11 trong gói kmeans (mapreduce/kmeans.jar)", is_table=True, space_before=2, space_after=1.5)
    add_styled_table(
        doc,
        headers=["Tên class (file)", "Cặp Key/Value đầu vào", "Cặp Key/Value đầu ra", "Vai trò chính"],
        rows=[
            ["KMeansMapper\n(KMeansMapper.java)", "LongWritable: byteOffset\nText: \"x0..x4\"", "IntWritable: clusterId\nText: \"x0..x4,1\"", "Nạp tâm từ HDFS, tìm cụm gần nhất, đếm điểm và tích lũy SSE_SCALED."],
            ["KMeansCombiner\n(KMeansCombiner.java)", "IntWritable: clusterId\nIterable<Text>: vector,cnt", "IntWritable: clusterId\nText: \"sum0..sum4,cnt\"", "Tổng hợp cục bộ để giảm dữ liệu truyền qua mạng khi shuffle."],
            ["KMeansReducer\n(KMeansReducer.java)", "IntWritable: clusterId\nIterable<Text>: sum,cnt", "IntWritable: clusterId\nText: \"c0..c4\\ttotalCnt\"", "Tính trung bình tọa độ xác định tâm cụm mới cho vòng lặp tiếp theo."],
            ["KMeansDriver\n(KMeansDriver.java)", "Tham số CLI:\ninput, output, K, iter, ε", "final_centroids.txt\nhistory.csv", "Điều phối ToolRunner, K-Means++ (seed=42), lặp hội tụ và sắp tâm theo giá."],
            ["AssignMapper &\nAssignReducer", "LongWritable: byteOffset\nText: \"x0..x4\"", "IntWritable: index (0..953)\nText: \"cid\\tdist\\tx0..x4\"", "Gán nhãn cuối cùng, tính khoảng cách tới tâm, giữ nguyên thứ tự SP0001..SP0954."],
        ],
        col_widths_cm=[3.3, 3.8, 3.9, 5.0],
        alignments=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.1,
        cell_pad=(24, 24, 44, 44),
        add_spacer=False,
    )

    # ==================================================================
    # PHẦN 4
    # ==================================================================
    h4 = add_h1(doc, "PHẦN 4. KẾT QUẢ THỰC NGHIỆM, ĐÁNH GIÁ VÀ KẾT LUẬN", space_before=2, space_after=4)
    h4.paragraph_format.page_break_before = True

    add_h2(doc, "4.1. Kết quả chạy và đánh giá hội tụ")
    add_body(
        doc,
        [
            "Khảo sát Elbow Method từ K = 2 đến K = 8 (Hình 4.1) cho thấy SSE giảm mạnh nhất từ K = 2 (69,1) xuống K = 3 (54,0) và ",
            ("K = 4 (44,6)", True),
            "; từ K = 5 trở đi độ dốc phẳng dần. Kết hợp tính dễ diễn giải nghiệp vụ điện thoại, nhóm chọn ",
            ("K = 4 phân khúc", True),
            ". Chạy Hadoop MapReduce Java 11 thực tế trên HDFS (",
            ("K = 4, maxIter = 20, ε = 0,0001", False, False, True),
            ") cho thấy SSE giảm đơn điệu từ ",
            ("94,754850", True),
            " (vòng 1) xuống ",
            ("52,284821", True),
            " (vòng 2) và hội tụ tại vòng 20 với ",
            (f"Final SSE = {summary['final_sse']:.6f}", True),
            ", ",
            ("max_shift = 0,000000", True),
            " (Hình 4.2). Chỉ số ",
            (f"Silhouette Score đạt {summary['silhouette_score']:.4f}", True),
            f", thậm chí cao hơn đôi chút so với đối chứng bằng scikit-learn KMeans (SSE = {facts['sk_sse']:.4f}, Silhouette = {facts['sk_sil']:.4f}).",
        ],
    )

    add_image_pair(
        doc,
        CHARTS_DIR / "1_elbow_method.png",
        "Hình 4.1. Phương pháp Elbow & Silhouette (K = 2..8)",
        CHARTS_DIR / "2_sse_convergence.png",
        "Hình 4.2. Đường hội tụ SSE qua 20 vòng lặp MapReduce",
        width_cm=7.65,
    )
    add_image_pair(
        doc,
        CHARTS_DIR / "3_scatter_price_ram.png",
        "Hình 4.3. Phân tán Giá bán vs RAM (4 cụm & 4 tâm cụm)",
        CHARTS_DIR / "5_brand_distribution.png",
        "Hình 4.4. Quy mô phân khúc & Top 8 hãng điện thoại",
        width_cm=7.65,
    )

    # Extra crisp 5th chart (Price vs Camera) centered below so all 5 charts in charts/ appear in report
    p_cam = doc.add_paragraph()
    set_paragraph_spacing(p_cam, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_with_next=True)
    p_cam.add_run().add_picture(str(CHARTS_DIR / "4_scatter_price_camera.png"), width=Cm(11.4))
    add_caption(doc, "Hình 4.5. Phân tán Giá bán (triệu VNĐ) vs Camera chính (MP) của 4 cụm & 4 tâm cụm", is_table=False, space_before=1, space_after=2)

    h42 = add_h2(doc, "4.2. Phân tích 4 phân khúc điện thoại đọc từ MongoDB", space_before=2, space_after=2.5)
    h42.paragraph_format.page_break_before = True
    add_body(
        doc,
        "Bảng 4.1 tổng hợp kết quả sau khi chạy scripts/3_hdfs_to_mongo.py cập nhật ngược 954/954 bản ghi từ HDFS vào MongoDB (0 bản ghi null). Dữ liệu trong bảng được trích trực tiếp từ data/cluster_summary.json.",
    )
    add_caption(doc, "Bảng 4.1. Thống kê chi tiết 4 phân khúc điện thoại sau phân cụm (đọc từ MongoDB)", is_table=True)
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
                f"{cl['count']}\n({cl['share_pct']:.1f}%)",
                f"{sm['avg_price_vnd']/1e6:.2f}\n({sm['min_price_vnd']/1e6:.1f}–{sm['max_price_vnd']/1e6:.1f})",
                f"{sm['avg_ram_gb']:.2f} GB\n{sm['avg_storage_gb']:.1f} GB",
                f"{sm['avg_battery_mah']:,.0f} mAh\n{sm['avg_camera_mp']:.1f} MP",
                top_b,
                f"{rep_label}\n({rep['phone_id']})",
            ]
        )
    add_styled_table(
        doc,
        headers=["Cụm", "Phân khúc", "Số mẫu\n(Tỷ lệ)", "Giá TB (tr)\n(Min–Max)", "RAM TB\nROM TB", "Pin TB\nCam TB", "Top 3 hãng", "Mẫu gần tâm nhất"],
        rows=c_rows,
        col_widths_cm=[0.85, 2.5, 1.45, 2.1, 1.7, 2.0, 2.85, 2.55],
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
        font_size=8.1,
        cell_pad=(28, 28, 42, 42),
    )

    add_body(
        doc,
        [
            ("Nhận xét chuyên sâu: ", True),
            "Bốn cụm phân tách rất rõ đặc điểm thị trường (Hình 4.3, 4.4). ",
            ("Cụm 1 (Tầm trung – Đa năng)", True),
            " chiếm hơn một nửa thị trường (485 mẫu, 50,8%), giá TB 7,91 triệu nhưng đã sở hữu cấu hình cân bằng (RAM 7,25 GB, pin 4.860 mAh, camera 64,6 MP) do Xiaomi, Samsung và Realme cạnh tranh mạnh. ",
            ("Cụm 0 (Phổ thông – Giá rẻ)", True),
            " (318 mẫu, 33,3%, TB 3,76 triệu) vẫn duy trì pin lớn ~4.808 mAh nhưng tiết giảm RAM/ROM/camera. ",
            ("Điểm phát hiện đặc biệt giữa Cụm 2 và Cụm 3: ", True),
            f"Cụm 3 (",
            ("Cao cấp – Flagship", True),
            f", giá TB 32,49 triệu VNĐ) lại có RAM TB (7,46 GB), pin TB (4.041 mAh) và camera TB (35,59 MP) thấp hơn Cụm 2 (",
            ("Cận cao cấp – Hiệu năng cao", True),
            ", giá TB 19,47 triệu VNĐ: RAM 12,45 GB, pin 4.854 mAh, camera 71,77 MP). Nguyên nhân là ",
            (f"Apple chiếm tới {facts['c3_apple']}/{facts['c3_total']} mẫu (46,0%) trong Cụm 3", True),
            ": các dòng iPhone định giá rất cao dựa vào thương hiệu và tối ưu phần mềm hệ sinh thái iOS, không chạy đua thông số dung lượng RAM, mAh hay số MP camera như các hãng Android ở Cụm 2 (Vivo, Oppo, Samsung Ultra, Nubia).",
        ],
    )

    add_h2(doc, "4.3. Minh họa ứng dụng Web Demo (Streamlit)")
    add_body(
        doc,
        "Nhóm xây dựng Web Dashboard tương tác tại app.py kết nối trực tiếp MongoDB bigdata_phones (chạy 1 cú click bằng start_web.bat tại http://localhost:8501), kèm bộ script run_all.bat và tài liệu README.md giúp sao chép sang máy Windows khác chạy lại dễ dàng.",
    )
    add_caption(doc, "Bảng 4.2. Các chức năng chính trên 4 tab của ứng dụng Web Streamlit (app.py)", is_table=True)
    add_styled_table(
        doc,
        headers=["Tab", "Chức năng chính", "Nguồn dữ liệu / Kỹ thuật"],
        rows=[
            [("Tab 1", True), "Tổng quan & Biểu đồ: 4 thẻ KPI, bảng thống kê, biểu đồ phân cụm tương tác (tùy chọn trục X/Y + tâm cụm), đường hội tụ SSE và Top 8 hãng.", "MongoDB Aggregation Pipeline + Altair tương tác."],
            [("Tab 2", True), "Tra cứu dữ liệu: Lọc theo phân khúc, hãng, khoảng giá (slider), tìm kiếm regex theo tên/mã SP và tải kết quả CSV (utf-8-sig).", "Truy vấn trực tiếp col.find() trên MongoDB."],
            [("Tab 3", True), "Dự đoán phân khúc máy mới: Nhập Giá, RAM, ROM, Pin, Camera → gán nhãn tức thì, vẽ biểu đồ khoảng cách 4 tâm và gợi ý Top 5 máy tương tự.", "Min-Max theo scaler_params.json + Euclid tới tâm cụm trong cluster_metadata."],
            [("Tab 4", True), "Kiến trúc & Thông số Hadoop: Hiển thị K, số vòng lặp, SSE, Silhouette, sơ đồ pipeline, bảng tâm cụm gốc/chuẩn hóa và xem 5 ảnh 300 DPI.", "Đọc từ cluster_metadata và thư mục charts/."],
        ],
        col_widths_cm=[1.6, 8.9, 5.5],
        alignments=[WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.4,
        cell_pad=(28, 28, 48, 48),
    )

    h44 = add_h2(doc, "4.4. Kết luận, hạn chế, hướng phát triển và phân công công việc", space_before=2, space_after=2.5)
    h44.paragraph_format.page_break_before = True
    add_bullet(doc, "Kết luận: ", "Đề tài đã xây dựng hoàn chỉnh hệ thống Big Data thuần Windows tích hợp MongoDB, HDFS, Hadoop MapReduce K-Means (Java 11) và Streamlit; xử lý thành công 954 mẫu điện thoại, hội tụ ổn định (SSE = 47,059459; Silhouette = 0,3391) và tạo ra 4 phân khúc phản ánh sát thực tế thị trường.")
    add_bullet(doc, "Hạn chế & Hướng phát triển: ", "Dataset hiện tại có quy mô nhỏ (954 dòng) và chưa xét yếu tố phi cấu trúc (chipset, chất lượng màn hình OLED/120Hz, đánh giá người dùng). Hướng mở rộng là thu thập dữ liệu thời gian thực từ các sàn TMĐT Việt Nam (vài trăm nghìn bản ghi), bổ sung đặc trưng one-hot (5G, NFC, hệ điều hành) và so sánh với Apache Spark MLlib / cụm Linux đa node.")

    add_caption(doc, "Bảng 4.3. Phân công công việc của các thành viên Nhóm 9 (Lớp 66TTNT1)", is_table=True)
    add_styled_table(
        doc,
        headers=["STT", "Họ và tên", "MSV", "Nhiệm vụ chính đảm nhận", "Hoàn thành"],
        rows=[
            ["1", "Vũ Đức Hải Nam", "2451261036", "Thiết lập môi trường Windows (Java 11, Hadoop, MongoDB), cài đặt pipeline Python, viết & chạy MapReduce K-Means (Java 11), tích hợp GitHub & Web Streamlit.", "100%"],
            ["2", "Đỗ Hải Anh", "2451260969", "Tìm kiếm & khảo sát dữ liệu điện thoại, kiểm thử quy trình làm sạch/chuẩn hóa Min-Max, phân tích đặc trưng 4 phân khúc và xây dựng Slide thuyết trình.", "100%"],
            ["3", "Nguyễn Ngọc Thành", "2451261059", "Thiết kế cơ sở dữ liệu & câu truy vấn MongoDB Aggregation, kiểm thử ứng dụng Web Streamlit, tổng hợp nhật ký lỗi và biên soạn Báo cáo Word chuẩn TLU.", "100%"],
        ],
        col_widths_cm=[0.9, 3.6, 2.3, 7.6, 1.6],
        alignments=[
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
        ],
        font_size=8.4,
        cell_pad=(28, 28, 46, 46),
    )

    p_ref_h = doc.add_paragraph()
    set_paragraph_spacing(p_ref_h, before=4, after=2, line=1.1, align=WD_ALIGN_PARAGRAPH.LEFT, keep_with_next=True)
    r_ref_h = p_ref_h.add_run("TÀI LIỆU THAM KHẢO")
    set_run_font(r_ref_h, size_pt=10.5, bold=True, color=NAVY_RGB)

    refs = [
        "[1] Apache Software Foundation, \"Apache Hadoop 3.3.0 Documentation – MapReduce Tutorial & HDFS Architecture,\" https://hadoop.apache.org/docs/r3.3.0/, 2020.",
        "[2] MongoDB Inc., \"MongoDB Manual – Aggregation Pipeline & Indexes,\" https://www.mongodb.com/docs/manual/, 2026.",
        "[3] D. Arthur and S. Vassilvitskii, \"k-means++: The Advantages of Careful Seeding,\" in Proc. 18th Annu. ACM-SIAM Symp. Discrete Algorithms (SODA), 2007, pp. 1027–1035.",
        "[4] Dataset smartphones_cleaned_v6.csv, https://github.com/adas754/sql_notes_1.",
    ]
    for ref in refs:
        pr = doc.add_paragraph()
        set_paragraph_spacing(pr, before=0, after=1.2, line=1.08, align=WD_ALIGN_PARAGRAPH.LEFT)
        rr = pr.add_run(ref)
        set_run_font(rr, size_pt=8.9, color=MUTED_RGB)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUTPUT_DOCX))
    print(f"SAVED: {OUTPUT_DOCX} ({OUTPUT_DOCX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    project_facts = load_project_facts()
    build_report(project_facts)
