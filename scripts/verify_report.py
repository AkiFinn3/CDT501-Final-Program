import csv, json, hashlib, platform, sys
from pathlib import Path
from decimal import Decimal
import pdfplumber
ROOT=Path(__file__).resolve().parent.parent

def rows(p):
    with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def main():
    checks=[]
    def check(name,actual,expected):
        checks.append(dict(check=name,actual=actual,expected=expected,passed=actual==expected))
    ext=json.loads((ROOT/"results/extraction/extract_fragments.json").read_text(encoding="utf-8"))
    for key,n in [("fragments",5),("rows",137),("cells",548)]:check(key,ext["totals"][key],n)
    check("source PDF SHA256",hashlib.sha256((ROOT/"inputs/annual_report.pdf").read_bytes()).hexdigest(),"5299f4940e2ce4e91084b73dc457d558b9d335fa76fbfee6227e4254eb7f4a30")
    m=json.loads((ROOT/"results/evaluation/metrics.json").read_text(encoding="utf-8"))
    for tag,correct,holdout,scope,consol in [("baseline",3,1,104,135),("proposed",4,2,135,104),("ablation",3,1,104,135)]:
        v=m["methods"][tag]
        for key,a,b in [("pair_accuracy",correct,4),("heldout_pair_accuracy",holdout,2),("row_scope_accuracy",scope,135),("nonempty_amount_exact",97,97),("blank_amount_preserved",111,111),("reference_cell_source_completeness",416,416),("reference_cell_rawtext_and_bbox",416,416),("non_null_ref_bbox_accuracy",401,401)]:
            check(tag+" "+key,v[key],dict(correct=a,total=b))
        check(tag+" consolidated rows",v["consolidated_output_rows"],consol)
        check(tag+" intentional no bbox",v["intentional_no_bbox_ref_cells"],15)
    data=rows(ROOT/"results/proposed/merged_statements.csv")
    c=[r for r in data if r["会计范围"]=="合并报表"]
    check("parent rows",sum(r["会计范围"]=="母公司报表" for r in data),31)
    check("reference blank cells",sum(not r[k] for r in c for k in ["项目","附注","2024年12月31日","2023年12月31日"]),176)
    idx={r["项目"]:r for r in c}
    equations=[("资产总计",["负债合计","所有者权益（或股东权益）合计"]),("资产总计",["流动资产合计","非流动资产合计"]),("负债合计",["流动负债合计","非流动负债合计"]),("所有者权益（或股东权益）合计",["归属于母公司所有者权益（或股东权益）合计","少数股东权益"])]
    for year in ["2024年12月31日","2023年12月31日"]:
        for total,parts in equations:check(year+" "+total, str(sum(Decimal(idx[k][year]) for k in parts)),str(Decimal(idx[total][year])))
    for tag in ["baseline","proposed","ablation"]:
        for fn in ["merged_statements.csv","cell_trace.csv"]:
            check(tag+" historical byte match "+fn,(ROOT/"results"/tag/fn).read_bytes()==(ROOT/"historical_results"/tag/fn).read_bytes(),True)
    report=dict(passed=all(x["passed"] for x in checks),environment=dict(python=sys.version,platform=platform.platform(),pdfplumber=pdfplumber.__version__),checks=checks,notes="Historical timings are not current measurements. Reference cross-check is not human sign-off.")
    (ROOT/"results/report_consistency.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    for x in checks:
        if not x["passed"]:print("FAIL",x)
    print("Report consistency:","PASS" if report["passed"] else "FAIL",len(checks),"checks")
    return 0 if report["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
