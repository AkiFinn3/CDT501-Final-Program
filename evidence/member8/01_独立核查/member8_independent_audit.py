import pandas as pd, re, json
from pathlib import Path
from decimal import Decimal
import pdfplumber

ROOT = Path("Member7_Evaluation")
raw = pd.read_csv(ROOT/"inputs/source_original_rows.csv", encoding="utf-8-sig", dtype=str).fillna("")
gold = pd.read_csv(ROOT/"inputs/gold_consolidated.csv", encoding="utf-8-sig", dtype=str).fillna("")
trace = pd.read_csv(ROOT/"inputs/gold_trace.csv", encoding="utf-8-sig", dtype=str).fillna("")
pairs = pd.read_csv(ROOT/"inputs/gold_pairs.csv", encoding="utf-8-sig", dtype=str).fillna("")
raw_idx = {(r["表格块ID"], r["块内行号"]): r for r in raw.to_dict("records")}
def norm(s): return re.sub(r"\s+", "", (s or "").replace(",", ""))
row_ok, amount_ok, blank_ok = [], [], []
for g in gold.to_dict("records"):
    r = raw_idx.get((g["表格块ID"], g["块内行号"]))
    if not r:
        row_ok.append(False); continue
    vals = [r["原始列1"], r["原始列2"], r["原始列3"], r["原始列4"]]
    row_ok.append(norm(g["项目"]) == norm(vals[0]) and norm(g["附注"]) == norm(vals[1]))
    for col, v in [("2024年12月31日", vals[2]), ("2023年12月31日", vals[3])]:
        if not g[col]:
            blank_ok.append(v == "")
        else:
            try: amount_ok.append(Decimal(g[col].replace(",", "")) == Decimal(v.replace(",", "")))
            except Exception: amount_ok.append(False)
trace_ok = []
for t in trace.to_dict("records"):
    r = raw_idx.get((t["表格块ID"], t["块内行号"]))
    if not r:
        trace_ok.append(False); continue
    source = r.get("原始列"+str(t["列序号"]), "")
    trace_ok.append(norm(t["原始单元格文字"]) == norm(source))
bbox_present = sum(all(t[k] for k in ("x0","top","x1","bottom")) for t in trace.to_dict("records"))
bbox_missing = len(trace) - bbox_present
with pdfplumber.open(ROOT/"inputs/annual_report.pdf") as pdf:
    p61 = re.sub(r"\s+", "", pdf.pages[60].extract_text() or "")
    title_present = "母公司资产负债表" in p61
result = {
 "raw_rows_including_headers": len(raw),
 "fragment_rows": raw.groupby("表格块ID").size().to_dict(),
 "consolidated_reference_rows": len(gold),
 "row_item_note_matches": {"correct": sum(row_ok), "total": len(row_ok)},
 "nonempty_amount_exact": {"correct": sum(amount_ok), "total": len(amount_ok)},
 "blank_amount_preserved": {"correct": sum(blank_ok), "total": len(blank_ok)},
 "trace_text_matches": {"correct": sum(trace_ok), "total": len(trace_ok)},
 "trace_bbox_present": bbox_present,
 "trace_bbox_intentionally_absent": bbox_missing,
 "page61_parent_statement_title_found": title_present,
 "relation_labels": pairs.to_dict("records")
}
Path("member8_audit_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))
