#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract_tables.py -- 成员5：中文年报跨页财务表格的片段与单元格提取模块。

职责边界（与分工一致）
    本模块只负责 PDF -> 表格片段 + 单元格（原文、页码、表格编号、坐标）。
    它不判断跨页是否应合并，也不产出合并后的表；那是 merge_tables.py（成员6）的职责。
    它不读取任何参考/标注文件，全部结构性结论只来自 PDF 本身。

坐标约定
    单位 pt；原点在页面左上角；x 向右增大，y 向下增大。
    单元格 bbox = [x0, top, x1, bottom]，与 pdfplumber 的 top/bottom 语义一致。

用法
    python extract_tables.py --pdf ../input/<原件>.pdf --pages 58-61 --out samples
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

import pdfplumber

# --------------------------------------------------------------------------
# 参数（集中在此，便于写进报告第 5 节的参数说明）
# --------------------------------------------------------------------------

DEFAULT_PAGE_OFFSET = 0       # 印刷页码 = PDF 页序号(0基) + 1 + offset
                              # 原件：印刷页码与整册页序一致 -> offset=0
                              # 4页节选：其第1页 = 原报告第58页 -> offset=57
TABLE_SETTINGS = {
    "vertical_strategy": "lines",
    "horizontal_strategy": "lines",
    "snap_tolerance": 3,
    "join_tolerance": 3,
    "edge_min_length": 3,
}
ROW_TOL = 0.5                 # 坐标比对容差(pt)，供检查脚本使用
SECTION_HEADER_WIDTH_RATIO = 0.9   # 单元格宽度 >= 表宽 x 该比例 -> 视为跨列分节标题

COORD_SYSTEM = {
    "unit": "pt",
    "origin": "top-left",
    "y_axis": "down",
    "page_spec": "595.32 x 841.92",
    "bbox_order": ["x0", "top", "x1", "bottom"],
}

# 明确禁止读取的参考文件特征（自查用；check_extraction.py 会做 AST 校验）
REFERENCE_NAME_MARKERS = ("参考", "溯源", "标注", "逐页原始表格")


# --------------------------------------------------------------------------
# 工具函数
# --------------------------------------------------------------------------

def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_pages(spec: str) -> List[int]:
    """'58-61' 或 '58,60' -> [58, 59, 60, 61] / [58, 60]"""
    pages: List[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    return sorted(dict.fromkeys(pages))


def r3(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(float(v), 3)


def cell_bbox(cell: Optional[Tuple[float, float, float, float]]) -> Optional[List[float]]:
    if cell is None:
        return None
    return [r3(cell[0]), r3(cell[1]), r3(cell[2]), r3(cell[3])]


_DATE_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
# "编制单位：贵州茅台酒股份有限公司" 里的 "单位" 不是金额单位，必须排除
_UNIT_RE = re.compile(r"(?<!编制)单位\s*[：:]\s*([^\s币]+)")
_CURRENCY_RE = re.compile(r"币种\s*[：:]\s*([^\s]+)")


def looks_like_header_row(cells: List[Optional[str]], first_cell_bbox_wide: bool) -> bool:
    """表头判据：首格为'项目'类词，且出现'附注'，且存在日期类列名。

    只用局部证据，不跨页推断，因此续表(无表头)会得到 False。
    """
    if first_cell_bbox_wide:
        return False
    texts = [(c or "").strip() for c in cells]
    if not texts or not texts[0]:
        return False
    if texts[0] not in ("项目", "项目名称", "科　目", "科目"):
        return False
    rest = " ".join(texts[1:])
    return ("附注" in rest) and bool(_DATE_RE.search(rest))


def detect_title_block(page, table_bbox) -> Dict[str, Any]:
    """在表格上方的空白带里找 报表标题 / 日期 / 编制单位 / 单位行。

    只向上取有限高度，避免把正文段落误当作标题。
    """
    out: Dict[str, Any] = {
        "report_title": None,
        "date_line": None,
        "entity_line": None,
        "unit_line": None,
        "unit": None,
        "currency": None,
        "statement_scope": None,
        "statement_scope_source": None,
    }
    top = table_bbox[1]
    band_top = max(0.0, top - 130)
    band = page.crop((0, band_top, page.width, top), strict=False)
    text = (band.extract_text() or "").replace("\n", " ")

    m_title = re.search(r"(合并资产负债表|母公司资产负债表|合并利润表|母公司利润表|"
                        r"合并现金流量表|母公司现金流量表|合并所有者权益变动表|"
                        r"母公司所有者权益变动表)", text)
    if m_title:
        out["report_title"] = m_title.group(1)
        out["statement_scope"] = "consolidated" if m_title.group(1).startswith("合并") else "parent"
        out["statement_scope_source"] = "title_line"

    m_date = _DATE_RE.search(text)
    if m_date:
        out["date_line"] = m_date.group(0).replace(" ", "")

    m_ent = re.search(r"编制单位\s*[：:]\s*([^\s]+)", text)
    if m_ent:
        out["entity_line"] = m_ent.group(1)

    m_unit = _UNIT_RE.search(text)
    if m_unit:
        out["unit"] = m_unit.group(1)
        m_cur = _CURRENCY_RE.search(text)
        if m_cur:
            out["currency"] = m_cur.group(1)
        out["unit_line"] = f"单位：{out['unit']}" + (f" 币种：{out['currency']}" if out["currency"] else "")
    return out


def column_years_from_header(cells: List[Optional[str]]) -> List[Optional[int]]:
    years: List[Optional[int]] = []
    for c in cells:
        m = _DATE_RE.search(c or "")
        years.append(int(m.group(1)) if m else None)
    return years


# --------------------------------------------------------------------------
# 主提取
# --------------------------------------------------------------------------

def extract_fragment(page, table, printed_page: int, page_index: int,
                     table_number: int, table_id: str) -> Dict[str, Any]:
    warnings: List[Dict[str, Any]] = []
    table_bbox = [r3(v) for v in table.bbox]
    table_width = table_bbox[2] - table_bbox[0]

    title_block = detect_title_block(page, table.bbox)

    rows_out: List[Dict[str, Any]] = []
    header_present = False
    column_years: Optional[List[Optional[int]]] = None

    for ri, row in enumerate(table.rows, start=1):
        cells_out: List[Dict[str, Any]] = []
        raw_texts: List[Optional[str]] = []

        # 该行里"有效"的单元格（线框策略下，跨列合并会把其余格置为 None）
        valid_cells = [c for c in row.cells if c is not None]
        row_spans_columns = len(valid_cells) == 1 and len(row.cells) > 1

        for ci, cell in enumerate(row.cells, start=1):
            bbox = cell_bbox(cell)
            if cell is None:
                # 被跨列合并吃掉的格子：保留占位，坐标为空，绝不臆造内容
                cells_out.append({
                    "column_id": ci,
                    "bbox": None,
                    "raw_text": "",
                    "is_empty": True,
                    "is_merged_span": True,
                    "is_section_header": False,
                    "text_lines": [],
                    "n_text_lines": 0,
                    "join_method": "none",
                    "year": None,
                })
                raw_texts.append(None)
                continue

            try:
                txt = page.crop(cell, strict=False).extract_text()
            except Exception as exc:  # 个别裁剪失败不应整页失败
                txt = None
                warnings.append({
                    "kind": "cell_text_failed",
                    "page": printed_page, "table_id": table_id,
                    "row_no": ri, "column_id": ci, "detail": repr(exc),
                })
            txt = txt if txt is not None else ""
            lines = [ln for ln in txt.split("\n")]
            width = bbox[2] - bbox[0]
            is_section = index_is_section(width, table_width, len(valid_cells))

            cells_out.append({
                "column_id": ci,
                "bbox": bbox,
                "raw_text": txt,
                "is_empty": txt.strip() == "",
                "is_merged_span": False,
                "is_section_header": is_section,
                "text_lines": lines,
                "n_text_lines": len(lines),
                "join_method": "single" if len(lines) <= 1 else "newline_joined",
                "year": None,
            })
            raw_texts.append(txt)

        first_wide = row_spans_columns
        if ri == 1:
            header_present = looks_like_header_row(raw_texts, first_wide)
            if header_present:
                column_years = column_years_from_header(raw_texts)
            else:
                warnings.append({
                    "kind": "header_absent",
                    "page": printed_page, "table_id": table_id,
                    "detail": "首行不是表头；本片段可能是续页，表名/年份需上游传递",
                })

        if row_spans_columns:
            warnings.append({
                "kind": "section_header_row",
                "page": printed_page, "table_id": table_id, "row_no": ri,
                "detail": "整行只有一个跨列格，按分节标题保留原文",
            })

        for c in cells_out:
            if column_years and c["column_id"] - 1 < len(column_years):
                c["year"] = column_years[c["column_id"] - 1]

        rows_out.append({
            "row_no": ri,
            "row_id": f"{table_id}_r{ri:03d}",
            "bbox": [r3(v) for v in row.bbox],
            "n_cells": len(cells_out),
            "cells": cells_out,
        })

    n_cells = sum(r["n_cells"] for r in rows_out)
    n_empty = sum(1 for r in rows_out for c in r["cells"] if c["is_empty"])
    n_merged = sum(1 for r in rows_out for c in r["cells"] if c["is_merged_span"])
    n_wrapped = sum(1 for r in rows_out for c in r["cells"] if c["n_text_lines"] > 1)

    # 空单元格按片段汇总为一条警告，避免逐格刷屏；明细已在 cells[].is_empty
    if n_empty:
        warnings.append({
            "kind": "empty_cells_present",
            "page": printed_page, "table_id": table_id,
            "detail": f"本片段有 {n_empty} 个空白单元格，原文保持空白，不解释为 0",
            "count": n_empty,
        })

    return {
        "schema_version": "1.0",
        "document_id": None,  # 由 write_outputs 按源 PDF 文件名回填
        "page": printed_page,
        "page_index": page_index,
        "table_number": table_number,
        "table_id": table_id,
        "bbox": table_bbox,
        "coord_system": COORD_SYSTEM,
        "title_block": title_block,
        "header_present": header_present,
        "column_years": column_years,
        "n_rows": len(rows_out),
        "n_cols": len(table.rows[0].cells) if table.rows else 0,
        "n_cells": n_cells,
        "n_empty_cells": n_empty,
        "n_merged_span_cells": n_merged,
        "n_wrapped_text_cells": n_wrapped,
        "warnings": warnings,
        "rows": rows_out,
    }


def index_is_section(width: float, table_width: float, n_valid: int) -> bool:
    return n_valid == 1 and table_width > 0 and width >= table_width * SECTION_HEADER_WIDTH_RATIO


def extract(pdf_path: str, pages: List[int], offset: int) -> Dict[str, Any]:
    fragments: List[Dict[str, Any]] = []
    with pdfplumber.open(pdf_path) as pdf:
        n_pages = len(pdf.pages)
        for printed in pages:
            idx = printed - offset - 1
            if idx < 0 or idx >= n_pages:
                raise SystemExit(f"页码 {printed} 超出 PDF 范围（共 {n_pages} 页）")
            page = pdf.pages[idx]
            tables = page.find_tables(table_settings=TABLE_SETTINGS)
            for ti, t in enumerate(tables, start=1):
                tid = f"p{printed:03d}_t{ti}"
                frag = extract_fragment(page, t, printed, idx, ti, tid)
                frag["document_id"] = None  # 由调用方统一回填
                fragments.append(frag)
    return {
        "schema_version": "1.0",
        "source": {
            "pdf": os.path.basename(pdf_path),
            "sha256": sha256_of(pdf_path),
            "n_pages": n_pages,
            "extractor": "pdfplumber",
            "extractor_version": getattr(pdfplumber, "__version__", "unknown"),
            "table_settings": TABLE_SETTINGS,
            "page_offset": offset,
            "pages_requested": pages,
        },
        "totals": {
            "fragments": len(fragments),
            "rows": sum(f["n_rows"] for f in fragments),
            "cells": sum(f["n_cells"] for f in fragments),
            "empty_cells": sum(f["n_empty_cells"] for f in fragments),
            "merged_span_cells": sum(f["n_merged_span_cells"] for f in fragments),
            "wrapped_text_cells": sum(f["n_wrapped_text_cells"] for f in fragments),
            "warnings": sum(len(f["warnings"]) for f in fragments),
        },
        "fragments": fragments,
    }


def write_outputs(result: Dict[str, Any], outdir: str) -> None:
    os.makedirs(outdir, exist_ok=True)
    doc_id = os.path.splitext(result["source"]["pdf"])[0]
    for f in result["fragments"]:
        f["document_id"] = doc_id
    with open(os.path.join(outdir, "extract_fragments.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    with open(os.path.join(outdir, "extract_cells.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow([
            "document_id", "page", "table_id", "table_number", "row_id", "row_no",
            "column_id", "raw_text", "x0", "top", "x1", "bottom",
            "is_empty", "is_merged_span", "is_section_header", "n_text_lines",
            "join_method", "year", "unit", "currency", "statement_scope", "header_present",
        ])
        for frag in result["fragments"]:
            tb = frag["title_block"]
            for row in frag["rows"]:
                for c in row["cells"]:
                    bb = c["bbox"] or [None, None, None, None]
                    w.writerow([
                        frag["document_id"], frag["page"], frag["table_id"], frag["table_number"],
                        row["row_id"], row["row_no"], c["column_id"],
                        c["raw_text"], bb[0], bb[1], bb[2], bb[3],
                        int(c["is_empty"]), int(c["is_merged_span"]), int(c["is_section_header"]),
                        c["n_text_lines"], c["join_method"], c["year"],
                        tb["unit"], tb["currency"], tb["statement_scope"],
                        int(frag["header_present"]),
                    ])


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="提取中文年报财务表格片段与单元格（成员5）")
    ap.add_argument("--pdf", required=True, help="源 PDF 路径")
    ap.add_argument("--pages", default="58-61", help="印刷页码范围，如 58-61")
    ap.add_argument("--page-offset", type=int, default=DEFAULT_PAGE_OFFSET,
                    help="印刷页码 - PDF 0基页序号的偏移（本案例为 57）")
    ap.add_argument("--out", default="samples", help="输出目录")
    args = ap.parse_args(argv)

    pages = parse_pages(args.pages)
    result = extract(args.pdf, pages, args.page_offset)
    write_outputs(result, args.out)

    t = result["totals"]
    print(f"PDF: {result['source']['pdf']}")
    print(f"sha256: {result['source']['sha256']}")
    print(f"pdfplumber: {result['source']['extractor_version']}")
    print(f"片段 {t['fragments']} 个，行 {t['rows']}，单元格 {t['cells']}"
          f"（空 {t['empty_cells']}，跨列合并占位 {t['merged_span_cells']}，"
          f"换行 {t['wrapped_text_cells']}），警告 {t['warnings']} 条")
    for f in result["fragments"]:
        tb = f["title_block"]
        print(f"  {f['table_id']}: rows={f['n_rows']} header={f['header_present']} "
              f"title={tb['report_title']} unit={tb['unit']} "
              f"scope={tb['statement_scope']}")
    print(f"输出: {os.path.join(args.out, 'extract_fragments.json')}, "
          f"{os.path.join(args.out, 'extract_cells.csv')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
