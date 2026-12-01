#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CDT501 C1 小组项目 · 成员6
合并判断与来源追溯模块（第一部分：跨页片段关系判定）

输入
----
1. 成员5的逐页片段输出（逐页原始表格.csv）：
   来源页码, 表格块ID, 块内行号, 原始列1..原始列4
2. 片段元数据（来源与核对记录.json）：片段 bbox、页码、表号
3. 原年报 PDF：仅用于读取表格上方的报表标题、单位行和签字行
   （这些信息不在片段 CSV 中，必须回到页面版式获取）

输出
----
- output/statements.json     合并后的报表结构（含逐行来源，供 export_csv.py 使用）
- output/合并判定日志.csv     每对相邻片段的关系判定、证据与理由
- output/合并判定日志.json    同上，保留完整证据字段，便于复核

判定原则（与第4节技术方案一致）
--------------------------------
边界优先：先找新报表标题、签字行、表头期间冲突；
连续性佐证：页码相邻、列数/列义兼容、续表无重复表头、左片段未以整表合计收尾；
疑义转复核：证据不足或单位冲突时判 review，保守地不合并，绝不静默换算。
页码相邻或列数一致都不能单独触发合并。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# 可调参数（报告第5节参数表引用这些常量）
# ---------------------------------------------------------------------------
TITLE_RE = re.compile(
    r"^(合并|母公司)?\s*(资产负债表|利润表|现金流量表|所有者权益变动表|股东权益变动表)$"
)
UNIT_RE = re.compile(r"单位\s*[:：]\s*(\S+)\s*币种\s*[:：]\s*(\S+)")
SIGNATURE_RE = re.compile(r"^(公司负责人|法定代表人|单位负责人|企业负责人)\s*[:：]")

HEADER_FIRST_CELL = "项目"
HEADER_SECOND_CELL = "附注"

# 整表收尾项目：出现在左片段末行时，说明该报表很可能已经结束
CLOSING_ITEMS = {
    "资产总计",
    "负债合计",
    "负债和所有者权益总计",
    "负债和所有者权益（或股东权益）总计",
    "所有者权益合计",
    "所有者权益（或股东权益）合计",
    "归属于母公司所有者权益合计",
    "归属于母公司所有者权益（或股东权益）合计",
}

SCOPE_BY_PREFIX = {"合并": "合并报表", "母公司": "母公司报表"}
DEFAULT_DOCUMENT_ID = "MOUTAI_2024_AR"
DEFAULT_SOURCE_URL = (
    "https://static.cninfo.com.cn/finalpage/2025-04-03/1222993920.PDF"
)


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------
@dataclass
class Fragment:
    """一个页面上的一个表格块（成员5的提取结果 + 版面上下文）。"""

    fragment_id: str
    page: int
    table_number: int
    rows: List[List[str]]
    bbox: Tuple[float, float, float, float]
    header_row_index: Optional[int] = None  # 0-based；None 表示续页无表头
    own_title: Optional[str] = None
    own_scope: Optional[str] = None
    title_bottom: Optional[float] = None
    unit: Optional[str] = None
    currency: Optional[str] = None
    unit_basis_page: Optional[int] = None
    raw_row_count: int = 0

    @property
    def top(self) -> float:
        return self.bbox[1]

    @property
    def bottom(self) -> float:
        return self.bbox[3]

    @property
    def column_count(self) -> int:
        return max((len(r) for r in self.rows), default=0)

    def data_rows(self) -> Iterable[Tuple[int, List[str]]]:
        """产出 (块内行号, 行)，块内行号从 1 开始，跳过表头行。"""
        for idx, row in enumerate(self.rows):
            if self.header_row_index is not None and idx == self.header_row_index:
                continue
            yield idx + 1, row


@dataclass
class PairDecision:
    left: Fragment
    right: Fragment
    decision: str  # merge / split / review
    rule: str
    reason: str
    evidence: Dict[str, Any] = field(default_factory=dict)
    header_action: str = "none"  # none / inherit / drop_duplicate_header

    def to_log_row(self, frag_to_stmt: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        ev = self.evidence
        mapping = frag_to_stmt or {}
        return {
            "左片段": self.left.fragment_id,
            "右片段": self.right.fragment_id,
            "左报表": mapping.get(self.left.fragment_id, ""),
            "右报表": mapping.get(self.right.fragment_id, ""),
            "左页码": str(self.left.page),
            "右页码": str(self.right.page),
            "判定": self.decision,
            "规则": self.rule,
            "页码关系": ev.get("page_relation", ""),
            "列数一致": "是" if ev.get("columns_compatible") else "否",
            "表头处理": {
                "inherit": "续页无表头，继承",
                "drop_duplicate_header": "重复表头，删除",
                "keep_as_new_header": "表头相同，保留为新表表头",
                "none": "不适用",
            }.get(self.header_action, self.header_action),
            "标题证据": ev.get("title_evidence", ""),
            "签字行证据": ev.get("signature_evidence", ""),
            "单位一致性": ev.get("unit_evidence", ""),
            "左表末项": ev.get("left_last_item", ""),
            "会计范围": ev.get("scope_evidence", ""),
            "理由": self.reason,
        }


# ---------------------------------------------------------------------------
# 读取输入
# ---------------------------------------------------------------------------
def read_fragments(csv_path: Path, meta_path: Optional[Path]) -> List[Fragment]:
    grouped: Dict[str, List[Tuple[int, List[str]]]] = {}
    pages: Dict[str, int] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        required = {"来源页码", "表格块ID", "块内行号"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{csv_path} 缺少字段: {sorted(missing)}")
        for rec in reader:
            fid = rec["表格块ID"].strip()
            row = [
                rec.get("原始列1", "") or "",
                rec.get("原始列2", "") or "",
                rec.get("原始列3", "") or "",
                rec.get("原始列4", "") or "",
            ]
            grouped.setdefault(fid, []).append((int(rec["块内行号"]), row))
            pages[fid] = int(rec["来源页码"])

    meta: Dict[str, Any] = {}
    if meta_path and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    bbox_by_id = {
        item["fragment_id"]: tuple(item["bbox"]) for item in meta.get("fragments", [])
    }

    fragments: List[Fragment] = []
    for fid, rows_with_no in grouped.items():
        rows_with_no.sort(key=lambda x: x[0])
        rows = [r for _, r in rows_with_no]
        if fid not in bbox_by_id:
            raise ValueError(f"片段 {fid} 缺少 bbox 元数据")
        m = re.match(r"p(\d+)_t(\d+)$", fid)
        table_no = int(m.group(2)) if m else 1
        header_idx = detect_header_row(rows)
        fragments.append(
            Fragment(
                fragment_id=fid,
                page=pages[fid],
                table_number=table_no,
                rows=rows,
                bbox=bbox_by_id[fid],  # type: ignore[arg-type]
                header_row_index=header_idx,
                raw_row_count=len(rows),
            )
        )
    fragments.sort(key=lambda f: (f.page, f.table_number))
    return fragments


def detect_header_row(rows: Sequence[Sequence[str]]) -> Optional[int]:
    for idx, row in enumerate(rows[:2]):
        if len(row) >= 2 and row[0].strip() == HEADER_FIRST_CELL and HEADER_SECOND_CELL in row[1]:
            return idx
    return None


def pdf_lines_provider(pdf: Any, cache: Dict[int, List[Dict[str, Any]]]):
    """返回 page_no -> 版面文字行 的取值函数；测试时可替换为假数据。"""

    def provider(page_no: int) -> List[Dict[str, Any]]:
        if page_no not in cache:
            page = pdf.pages[page_no - 1]
            cache[page_no] = page.extract_text_lines()
        return cache[page_no]

    return provider


def classify_title(text: str) -> Optional[str]:
    clean = re.sub(r"\s+", "", text or "")
    return clean if TITLE_RE.match(clean) else None


def title_scope(title: Optional[str]) -> Optional[str]:
    if not title:
        return None
    for prefix, scope in SCOPE_BY_PREFIX.items():
        if title.startswith(prefix):
            return scope
    return "未标明"


def find_own_title(
    lines: Sequence[Dict[str, Any]], table_top: float
) -> Tuple[Optional[str], Optional[float]]:
    """表格 bbox 上方最近的一条报表标题。"""
    candidates = [
        ln for ln in lines
        if classify_title(ln["text"]) and ln["bottom"] <= table_top + 1.0
    ]
    if not candidates:
        return None, None
    best = max(candidates, key=lambda ln: ln["bottom"])
    return classify_title(best["text"]), float(best["bottom"])


def find_unit_in_band(
    lines: Sequence[Dict[str, Any]], top: float, bottom: float
) -> Tuple[Optional[str], Optional[str]]:
    for ln in lines:
        if ln["bottom"] < top - 1.0 or ln["top"] > bottom + 1.0:
            continue
        m = UNIT_RE.search(re.sub(r"\s+", " ", ln["text"]))
        if m:
            return m.group(1), m.group(2)
    return None, None


def attach_page_context(lines_provider, fragments: Sequence[Fragment]) -> None:
    for frag in fragments:
        lines = lines_provider(frag.page)
        title, tbottom = find_own_title(lines, frag.top)
        frag.own_title = title
        frag.own_scope = title_scope(title)
        frag.title_bottom = tbottom
        if title and tbottom is not None:
            frag.unit, frag.currency = find_unit_in_band(lines, tbottom, frag.top)
        else:
            # 续页没有标题时，单位行若恰好在本页表格上方也记录下来（通常没有）
            frag.unit, frag.currency = find_unit_in_band(lines, 0.0, frag.top)
        if frag.unit:
            frag.unit_basis_page = frag.page


# ---------------------------------------------------------------------------
# 判定逻辑
# ---------------------------------------------------------------------------
def gap_lines(
    lines_provider,
    left: Fragment,
    right: Fragment,
) -> List[Dict[str, Any]]:
    """两个片段之间（左片段下方到右片段上方）的版面文字行。"""
    out: List[Dict[str, Any]] = []
    if left.page == right.page:
        lines = lines_provider(left.page)
        out = [ln for ln in lines if ln["top"] >= left.bottom - 1.0 and ln["bottom"] <= right.top + 1.0]
        return out

    left_lines = lines_provider(left.page)
    out.extend(ln for ln in left_lines if ln["top"] >= left.bottom - 1.0)
    # 跨页：中间页整页文字（正常情况没有）
    for page_no in range(left.page + 1, right.page):
        out.extend(lines_provider(page_no))
    right_lines = lines_provider(right.page)
    out.extend(ln for ln in right_lines if ln["bottom"] <= right.top + 1.0)
    return out


def normalize_header(row: Sequence[str]) -> List[str]:
    return [re.sub(r"\s+", "", c or "") for c in row]


def decide_pair(
    lines_provider,
    left: Fragment,
    right: Fragment,
    established_header: Optional[List[str]],
    statement_scope: Optional[str],
    statement_unit: Optional[str],
    statement_currency: Optional[str],
) -> PairDecision:
    lines = gap_lines(lines_provider, left, right)

    # --- 1. 边界证据 -------------------------------------------------------
    gap_titles = []
    signature_lines = []
    for ln in lines:
        title = classify_title(ln["text"])
        if title:
            gap_titles.append(title)
        if SIGNATURE_RE.match(re.sub(r"\s+", "", ln["text"])):
            signature_lines.append(ln["text"].strip())

    evidence: Dict[str, Any] = {
        "page_relation": (
            "同页" if left.page == right.page else f"跨页（{left.page}→{right.page}）"
        ),
        "gap_titles": gap_titles,
        "signature_lines": signature_lines,
        "title_evidence": "无" if not gap_titles else "发现新标题：" + "、".join(gap_titles),
        "signature_evidence": "无" if not signature_lines else "发现签字行：" + signature_lines[0],
        "left_last_item": clean_item(left.rows[-1][0]) if left.rows else "",
        "scope_evidence": (
            f"左={statement_scope or '未标明'}；右={right.own_scope or '继承'}"
        ),
    }

    # 先把列数、表头、单位证据全部算出来写进日志：
    # 这样即使最终因标题而分开，也能在日志里看到“列数和表头其实相同”，
    # 直接证明没有仅凭列数一致去合并。
    columns_compatible = left.column_count == right.column_count
    evidence["columns_compatible"] = columns_compatible
    evidence["column_count"] = f"{left.column_count}→{right.column_count}"

    header_action = "inherit"
    header_compatible = True
    if right.header_row_index is not None:
        right_header = normalize_header(right.rows[right.header_row_index])
        if established_header and right_header == established_header:
            header_action = "drop_duplicate_header"
            evidence["header_evidence"] = "右片段重复表头与已确认表头一致，删除重复表头"
        elif established_header:
            header_compatible = False
            evidence["header_evidence"] = "右片段表头与已确认表头不一致"
        else:
            header_action = "none"
            evidence["header_evidence"] = "右片段带表头，但左报表尚无已确认表头"
    else:
        evidence["header_evidence"] = "右片段无表头，按同一报表继承期间列"

    unit_conflict = bool(
        right.unit
        and statement_unit
        and (right.unit != statement_unit or right.currency != statement_currency)
    )
    if unit_conflict:
        evidence["unit_evidence"] = (
            f"冲突：左={statement_unit}/{statement_currency}，右={right.unit}/{right.currency}"
        )
    elif not right.unit:
        evidence["unit_evidence"] = (
            f"右片段未重复单位，继承左报表{statement_unit}/{statement_currency}"
        )
    else:
        evidence["unit_evidence"] = f"一致：{right.unit}/{right.currency}"

    # 1a. 两片段之间出现新的报表标题 → 一定是不同报表
    if gap_titles:
        new_scope = title_scope(gap_titles[-1])
        evidence["boundary"] = "new_statement_title"
        return PairDecision(
            left=left,
            right=right,
            decision="split",
            rule="B1_新报表标题",
            reason=(
                f"片段之间出现标题“{gap_titles[-1]}”，会计范围由"
                f"{statement_scope or '未标明'}变为{new_scope or '未标明'}；"
                "即使表头和列数相同也必须分开保存。"
            ),
            evidence=evidence,
            header_action=(
                "keep_as_new_header" if right.header_row_index is not None else "none"
            ),
        )

    # 1b. 两片段之间出现签字行 → 当前报表已结束
    if signature_lines:
        evidence["boundary"] = "signature_line"
        return PairDecision(
            left=left,
            right=right,
            decision="split",
            rule="B2_签字行收尾",
            reason="片段之间出现公司负责人签字行，视为当前报表结束，后续表格另起一张。",
            evidence=evidence,
        )

    # 1c. 右片段自带标题且与左报表范围不同 → 边界
    if right.own_title and right.own_scope and statement_scope and right.own_scope != statement_scope:
        evidence["boundary"] = "scope_change"
        return PairDecision(
            left=left,
            right=right,
            decision="split",
            rule="B3_会计范围变化",
            reason=f"右片段标题“{right.own_title}”的会计范围为{right.own_scope}，与左报表{statement_scope}不同。",
            evidence=evidence,
        )

    # --- 2. 表头与单位冲突（边界优先，但证据已写入日志）--------------------
    if not header_compatible:
        evidence["boundary"] = "header_conflict"
        return PairDecision(
            left=left,
            right=right,
            decision="split",
            rule="B4_表头冲突",
            reason="右片段表头与左报表已确认表头不一致，期间或列义发生变化。",
            evidence=evidence,
            header_action="none",
        )

    if unit_conflict:
        evidence["boundary"] = "unit_conflict"
        return PairDecision(
            left=left,
            right=right,
            decision="review",
            rule="U1_单位冲突",
            reason="两片段单位或币种不一致，不进行静默换算，转人工复核后再决定是否合并。",
            evidence=evidence,
            header_action=header_action,
        )

    # --- 3. 连续性佐证 -----------------------------------------------------
    page_adjacent = right.page == left.page or right.page == left.page + 1
    left_last_item = evidence["left_last_item"]
    left_not_closed = left_last_item not in CLOSING_ITEMS
    evidence["page_adjacent"] = page_adjacent
    evidence["left_not_closed"] = left_not_closed

    supports = sum(
        [
            bool(columns_compatible),
            header_action in {"inherit", "drop_duplicate_header"},
            left_not_closed,
            page_adjacent,
        ]
    )
    evidence["support_count"] = supports

    # 页码不相邻（跨了多页）→ 不是续表
    if not page_adjacent:
        evidence["boundary"] = "non_adjacent_pages"
        return PairDecision(
            left=left,
            right=right,
            decision="split",
            rule="C0_页码不相邻",
            reason=f"片段相隔不止一页（{left.page}→{right.page}），不判为续表。",
            evidence=evidence,
        )

    # 证据不足 → 复核，不合并
    if not columns_compatible or supports < 3:
        return PairDecision(
            left=left,
            right=right,
            decision="review",
            rule="C2_证据不足",
            reason=(
                f"连续性佐证仅{supports}/4项成立（列数一致={columns_compatible}、"
                f"表头可继承={header_action != 'none'}、左表未收尾={left_not_closed}、页码相邻={page_adjacent}），"
                "转人工复核，暂不合并。"
            ),
            evidence=evidence,
            header_action=header_action,
        )

    # 合并
    return PairDecision(
        left=left,
        right=right,
        decision="merge",
        rule="C1_连续性成立",
        reason=(
            f"无新标题/签字行，页码相邻，{left.column_count}列列义兼容，"
            f"右片段{'重复表头且一致（删除表头）' if header_action == 'drop_duplicate_header' else '无表头（继承期间列）'}，"
            f"左片段末项“{left_last_item}”不是整表收尾，判为同一报表续表。"
        ),
        evidence=evidence,
        header_action=header_action,
    )


# ---------------------------------------------------------------------------
# 组装报表
# ---------------------------------------------------------------------------
def clean_item(text: str) -> str:
    return re.sub(r"\s*\n\s*", "", (text or "").strip())


def build_statements(
    fragments: Sequence[Fragment],
    decisions: Sequence[PairDecision],
    document_id: str,
    source_url: str,
) -> List[Dict[str, Any]]:
    statements: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    decision_by_pair = {(d.left.fragment_id, d.right.fragment_id): d for d in decisions}

    def start_statement(frag: Fragment) -> Dict[str, Any]:
        scope = frag.own_scope
        name = frag.own_title or "未命名报表"
        unit = frag.unit
        currency = frag.currency
        unit_basis_page = frag.unit_basis_page
        return {
            "statement_id": f"S{len(statements) + 1}",
            "name": name,
            "scope": scope or "未标明",
            "unit": unit or "",
            "currency": currency or "",
            "unit_status": "explicit" if unit else "unknown",
            "unit_basis_page": unit_basis_page,
            "needs_review": bool(scope is None),
            "review_reasons": ([] if scope else ["报表标题缺失，会计范围未标明"]),
            "fragments": [frag.fragment_id],
            "header_dropped": 0,
            "rows": [],
        }

    def append_fragment(stmt: Dict[str, Any], frag: Fragment, drop_header: bool) -> None:
        for row_in_table, row in frag.data_rows():
            padded = (list(row) + [""] * 4)[:4]
            stmt["rows"].append(
                {
                    "row_no": len(stmt["rows"]) + 1,
                    "raw_item": padded[0],
                    "item": clean_item(padded[0]),
                    "note": clean_item(padded[1]),
                    "amount_2024_raw": padded[2],
                    "amount_2023_raw": padded[3],
                    "amount_2024": normalize_amount(padded[2]),
                    "amount_2023": normalize_amount(padded[3]),
                    "page": frag.page,
                    "table_id": frag.fragment_id,
                    "row_in_table": row_in_table,
                    "source_url": source_url,
                }
            )
        if drop_header:
            stmt["header_dropped"] += 1
        if frag.unit and not stmt["unit"]:
            stmt["unit"] = frag.unit
            stmt["currency"] = frag.currency or ""
            stmt["unit_basis_page"] = frag.unit_basis_page
            stmt["unit_status"] = "explicit"

    for pos, frag in enumerate(fragments):
        if current is None:
            current = start_statement(frag)
            append_fragment(current, frag, drop_header=False)
            statements.append(current)
            continue

        prev = fragments[pos - 1]
        decision = decision_by_pair[(prev.fragment_id, frag.fragment_id)]
        if decision.decision == "merge":
            append_fragment(current, frag, decision.header_action == "drop_duplicate_header")
            current["fragments"].append(frag.fragment_id)
        else:
            current = start_statement(frag)
            append_fragment(current, frag, drop_header=False)
            statements.append(current)

    # 单位状态：同一报表内由首个明确单位继承；没有明确单位则 unknown
    for stmt in statements:
        if not stmt["unit"]:
            stmt["unit_status"] = "unknown"
            stmt["needs_review"] = True
            stmt["review_reasons"].append("报表内未找到明确单位，保留原值，不换算")
        elif stmt["unit_status"] == "explicit" and stmt["unit_basis_page"] != stmt["rows"][0]["page"]:
            stmt["unit_status"] = "inherited"
    return statements


def normalize_amount(text: str) -> str:
    """移除以千位逗号、换行和空白；空白保持空白，不补 0。"""
    s = (text or "").strip().replace("\n", "").replace("\r", "")
    if not s:
        return ""
    s = s.replace(",", "").replace(" ", "")
    return s


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main(argv: Optional[Sequence[str]] = None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="成员6：跨页表格合并判断")
    parser.add_argument("--fragments", default=str(here / "data" / "逐页原始表格.csv"))
    parser.add_argument("--meta", default=str(here / "data" / "来源与核对记录.json"))
    parser.add_argument("--pdf", default=str(here / "data" / "贵州茅台2024年年度报告_来源原件.pdf"))
    parser.add_argument("--outdir", default=str(here / "output"))
    parser.add_argument("--document-id", default=DEFAULT_DOCUMENT_ID)
    parser.add_argument("--source-url", default=DEFAULT_SOURCE_URL)
    args = parser.parse_args(argv)

    fragments = read_fragments(Path(args.fragments), Path(args.meta))

    import pdfplumber  # 延迟导入，便于 --help 与单元测试

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    decisions: List[PairDecision] = []
    with pdfplumber.open(args.pdf) as pdf:
        lines_provider = pdf_lines_provider(pdf, {})
        attach_page_context(lines_provider, fragments)

        for idx in range(len(fragments) - 1):
            left, right = fragments[idx], fragments[idx + 1]

            # 当前已确认报表的表头、范围、单位（来自左片段所属报表的起点）
            stmt_frags = [fragments[0]]
            for j in range(idx):
                d = decisions[j]
                if d.decision == "merge":
                    stmt_frags.append(fragments[j + 1])
                else:
                    stmt_frags = [fragments[j + 1]]
            start = stmt_frags[0]
            established_header = None
            if start.header_row_index is not None:
                established_header = normalize_header(start.rows[start.header_row_index])
            scope = start.own_scope or (stmt_frags[0].own_scope)
            unit = next((f.unit for f in stmt_frags if f.unit), None)
            currency = next((f.currency for f in stmt_frags if f.currency), None)

            decisions.append(
                decide_pair(lines_provider, left, right, established_header, scope, unit, currency)
            )

    statements = build_statements(fragments, decisions, args.document_id, args.source_url)

    payload = {
        "document_id": args.document_id,
        "source_url": args.source_url,
        "generated_by": "merge_tables.py",
        "parameters": {
            "title_regex": TITLE_RE.pattern,
            "unit_regex": UNIT_RE.pattern,
            "signature_regex": SIGNATURE_RE.pattern,
            "closing_items": sorted(CLOSING_ITEMS),
            "min_support_count": 3,
        },
        "fragments": [
            {
                "fragment_id": f.fragment_id,
                "page": f.page,
                "table_number": f.table_number,
                "bbox": list(f.bbox),
                "rows": f.raw_row_count,
                "header_row_index": f.header_row_index,
                "own_title": f.own_title,
                "own_scope": f.own_scope,
                "unit": f.unit,
                "currency": f.currency,
            }
            for f in fragments
        ],
        "pairs": [
            {
                "left": d.left.fragment_id,
                "right": d.right.fragment_id,
                "decision": d.decision,
                "rule": d.rule,
                "reason": d.reason,
                "header_action": d.header_action,
                "evidence": d.evidence,
            }
            for d in decisions
        ],
        "statements": statements,
    }
    (outdir / "statements.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    frag_to_stmt = {
        fid: s["statement_id"] for s in statements for fid in s["fragments"]
    }
    log_rows = [d.to_log_row(frag_to_stmt) for d in decisions]
    with (outdir / "合并判定日志.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(log_rows[0].keys()))
        writer.writeheader()
        writer.writerows(log_rows)
    (outdir / "合并判定日志.json").write_text(
        json.dumps(payload["pairs"], ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 控制台摘要
    print("片段关系判定：")
    for d in decisions:
        print(f"  {d.left.fragment_id} → {d.right.fragment_id}: {d.decision} ({d.rule})")
    print("\n报表：")
    for s in statements:
        print(
            f"  {s['statement_id']} {s['name']} | {s['scope']} | "
            f"{len(s['rows'])}行 | 单位={s['unit'] or '未知'} | 片段={','.join(s['fragments'])}"
        )
    expected_merge = sum(1 for d in decisions if d.decision == "merge")
    expected_split = sum(1 for d in decisions if d.decision == "split")
    print(f"\n合并 {expected_merge} 组，分开 {expected_split} 组，复核 {len(decisions) - expected_merge - expected_split} 组")
    print(f"输出目录：{outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
