#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CDT501 C1 小组项目 · 成员6
合并判断与来源追溯模块（第二部分：导出与来源映射）

读取 merge_tables.py 产出的 statements.json，导出：
- output/merged_statements.csv       全部报表（合并 + 母公司片段），分析用宽表
- output/合并资产负债表.csv           合并资产负债表 104 行，字段与参考表对齐
- output/母公司资产负债表_片段.csv     母公司资产负债表 31 行（样本内仅 1 页）
- output/cell_trace.csv              416/548 个单元格的页码、表格块、行列与 bbox
- output/export_check.json           行数、单位、恒等式、范围隔离、来源完整率自检

来源追溯分两层：
1) 行级：每条数据带原始页码、表格块ID、块内行号；
2) 单元格级：每个单元格带列序号、原文、pdfplumber 页面坐标 bbox。
坐标单位为 PDF point，原点在页面左上，top/bottom 向下增加。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

DOCUMENT_ID_DEFAULT = "MOUTAI_2024_AR"
AMOUNT_COLUMNS = ("amount_2024", "amount_2023")
COLUMN_NAMES = ["项目", "附注", "2024年12月31日", "2023年12月31日"]
COLUMN_YEARS = ["", "", "2024", "2023"]


def load_statements(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def bbox_to_str(bbox: Optional[Sequence[float]]) -> str:
    if not bbox:
        return ""
    x0, top, x1, bottom = bbox
    return f"{x0:.3f},{top:.3f},{x1:.3f},{bottom:.3f}"


def build_table_index(pdf: Any, statements: Dict[str, Any]) -> Dict[str, Any]:
    """按片段 bbox 在对应页上定位 pdfplumber 表格对象，避免依赖表格出现顺序。"""
    index: Dict[str, Any] = {}
    pages: Dict[int, Any] = {}
    for frag in statements["fragments"]:
        page_no = frag["page"]
        if page_no not in pages:
            pages[page_no] = pdf.pages[page_no - 1]
        target = tuple(frag["bbox"])
        match = None
        for table in pages[page_no].find_tables():
            if all(abs(a - b) < 0.5 for a, b in zip(table.bbox, target)):
                match = table
                break
        if match is None:
            raise RuntimeError(f"页 {page_no} 未找到与 {frag['fragment_id']} 匹配的表格")
        index[frag["fragment_id"]] = match
    return index


def amount_to_decimal(text: str) -> Optional[Decimal]:
    s = (text or "").strip()
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def identity_checks(statements: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """核对 资产总计 = 负债合计 + 所有者权益合计。"""
    results: Dict[str, Any] = {}
    for stmt in statements:
        if "资产负债表" not in stmt["name"]:
            continue
        rows = stmt["rows"]
        for amount_key, label in (("amount_2024", "2024年12月31日"), ("amount_2023", "2023年12月31日")):
            lookup = {clean_key(r["item"]): r[amount_key] for r in rows}
            assets = amount_to_decimal(lookup.get("资产总计", ""))
            liab = amount_to_decimal(lookup.get("负债合计", ""))
            equity = amount_to_decimal(
                lookup.get("所有者权益（或股东权益）合计", lookup.get("所有者权益合计", ""))
            )
            complete = None not in (assets, liab, equity)
            ok = (assets == liab + equity) if complete else None
            results[f"{stmt['statement_id']}:{label}"] = {
                "资产总计": str(assets) if assets is not None else "",
                "负债合计": str(liab) if liab is not None else "",
                "权益合计": str(equity) if equity is not None else "",
                "是否核对": complete,
                "恒等式核对": ok,
                "说明": "样本片段内三项齐全" if complete else "样本片段内缺少合计项，未参与核对（不判为失败）",
            }
    return results


def clean_key(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def main(argv: Optional[Sequence[str]] = None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="成员6：合并结果导出与来源映射")
    parser.add_argument("--statements", default=str(here / "output" / "statements.json"))
    parser.add_argument("--pdf", default=str(here / "data" / "贵州茅台2024年年度报告_来源原件.pdf"))
    parser.add_argument("--outdir", default=str(here / "output"))
    parser.add_argument("--document-id", default=DOCUMENT_ID_DEFAULT)
    args = parser.parse_args(argv)

    payload = load_statements(Path(args.statements))
    statements = payload["statements"]
    source_url = payload.get("source_url", "")
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    import pdfplumber

    with pdfplumber.open(args.pdf) as pdf:
        table_index = build_table_index(pdf, payload)

        # ---------------- 宽表输出 ----------------
        wide_rows: List[Dict[str, str]] = []
        trace_rows: List[Dict[str, str]] = []
        row_global = 0
        for stmt in statements:
            for row in stmt["rows"]:
                row_global += 1
                row_id = f"R{row_global:03d}"
                if not stmt["unit"]:
                    row_unit_status = "unknown"
                elif row["page"] == stmt["unit_basis_page"]:
                    row_unit_status = "explicit"
                else:
                    row_unit_status = "inherited"
                wide_rows.append(
                    {
                        "行ID": row_id,
                        "报表ID": stmt["statement_id"],
                        "报表名称": stmt["name"],
                        "会计范围": stmt["scope"],
                        "项目": row["item"],
                        "附注": row["note"],
                        "2024年12月31日": row["amount_2024"],
                        "2023年12月31日": row["amount_2023"],
                        "金额单位": stmt["unit"],
                        "币种": stmt["currency"],
                        "单位状态": row_unit_status,
                        "单位依据页码": str(stmt["unit_basis_page"] or ""),
                        "原始页码": str(row["page"]),
                        "表格块ID": row["table_id"],
                        "块内行号": str(row["row_in_table"]),
                        "来源URL": source_url,
                    }
                )

                # 单元格级来源
                table = table_index[row["table_id"]]
                table_row = table.rows[row["row_in_table"] - 1]
                raw_cells = [row["raw_item"], row["note"], row["amount_2024_raw"], row["amount_2023_raw"]]
                for col_idx in range(4):
                    bbox = table_row.cells[col_idx] if col_idx < len(table_row.cells) else None
                    trace_rows.append(
                        {
                            "document_id": args.document_id,
                            "statement_id": stmt["statement_id"],
                            "statement_scope": stmt["scope"],
                            "row_id": row_id,
                            "column_id": str(col_idx + 1),
                            "column_name": COLUMN_NAMES[col_idx],
                            "page": str(row["page"]),
                            "table_id": row["table_id"],
                            "row_in_table": str(row["row_in_table"]),
                            "raw_text": raw_cells[col_idx],
                            "bbox": bbox_to_str(bbox),
                            "bbox_available": "1" if bbox else "0",
                            "year": COLUMN_YEARS[col_idx],
                            "unit": stmt["unit"],
                            "unit_status": row_unit_status,
                        }
                    )

    wide_fields = list(wide_rows[0].keys())
    with (outdir / "merged_statements.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=wide_fields)
        writer.writeheader()
        writer.writerows(wide_rows)

    for stmt in statements:
        stmt_rows = [r for r in wide_rows if r["报表ID"] == stmt["statement_id"]]
        filename = "合并资产负债表.csv" if "合并" in stmt["name"] else f"{stmt['name']}_片段.csv"
        with (outdir / filename).open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=wide_fields)
            writer.writeheader()
            writer.writerows(stmt_rows)

    trace_fields = list(trace_rows[0].keys())
    with (outdir / "cell_trace.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=trace_fields)
        writer.writeheader()
        writer.writerows(trace_rows)

    # ---------------- 自检 ----------------
    identity = identity_checks(statements)

    duplicate_items: Dict[str, Dict[str, int]] = {}
    for stmt in statements:
        per_stmt: Dict[str, int] = {}
        for row in stmt["rows"]:
            key = row["item"]
            if key:
                per_stmt[key] = per_stmt.get(key, 0) + 1
        duplicate_items[stmt["statement_id"]] = {
            k: v for k, v in per_stmt.items() if v > 1
        }
    repeated_retained = duplicate_items

    scope_leak = []
    for stmt in statements:
        allowed = set(stmt["fragments"])
        for row in stmt["rows"]:
            if row["table_id"] not in allowed:
                scope_leak.append(
                    {"statement_id": stmt["statement_id"], "table_id": row["table_id"]}
                )

    trace_complete = sum(1 for r in trace_rows if r["bbox_available"] == "1")
    missing_by_fragment = Counter(
        r["table_id"] for r in trace_rows if r["bbox_available"] == "0"
    )
    row_trace_complete = all(r["原始页码"] and r["表格块ID"] and r["块内行号"] for r in wide_rows)

    check = {
        "document_id": args.document_id,
        "statement_count": len(statements),
        "statements": [
            {
                "statement_id": s["statement_id"],
                "name": s["name"],
                "scope": s["scope"],
                "rows": len(s["rows"]),
                "unit": s["unit"],
                "currency": s["currency"],
                "unit_status": s["unit_status"],
                "unit_basis_page": s["unit_basis_page"],
                "fragments": s["fragments"],
                "header_dropped": s["header_dropped"],
                "needs_review": s["needs_review"],
                "review_reasons": s["review_reasons"],
            }
            for s in statements
        ],
        "row_count_total": len(wide_rows),
        "cell_count_total": len(trace_rows),
        "row_level_trace_complete": row_trace_complete,
        "row_unit_status_counts": dict(Counter(r["单位状态"] for r in wide_rows)),
        "cell_bbox_available": trace_complete,
        "cell_bbox_missing": len(trace_rows) - trace_complete,
        "cell_bbox_missing_by_fragment": dict(missing_by_fragment),
        "scope_leak": scope_leak,
        "repeated_item_names_retained": repeated_retained,
        "accounting_identity": identity,
    }

    # 与来源与核对记录.json 的恒等式结果对照（若存在）
    meta_path = Path(args.pdf).parent / "来源与核对记录.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        expected = meta.get("accounting_checks", {})
        comparisons = []
        for key, value in identity.items():
            label = key.split(":", 1)[1]
            if label in expected and value["是否核对"]:
                comparisons.append(expected[label].get("恒等式核对") == value["恒等式核对"])
        check["identity_matches_source_record"] = all(comparisons) if comparisons else None

    (outdir / "export_check.json").write_text(
        json.dumps(check, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("导出完成：")
    for s in check["statements"]:
        print(
            f"  {s['statement_id']} {s['name']}：{s['rows']}行，单位={s['unit'] or '未知'}，"
            f"片段={','.join(s['fragments'])}，复核={s['needs_review']}"
        )
    print(f"  宽表 {len(wide_rows)} 行，单元格来源 {len(trace_rows)} 个，bbox 缺失 {check['cell_bbox_missing']} 个")
    print(f"  行级来源完整：{row_trace_complete}；跨范围串表：{len(scope_leak)}")
    print("  恒等式：" + "；".join(f"{k}={v['恒等式核对']}" for k, v in identity.items()))
    print(f"  保留的重复项目名：{repeated_retained}")
    print(f"输出目录：{outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
