#!/usr/bin/env python3
"""Reproduce all Member-7 outputs from source PDF and the unaltered group code."""
import argparse,subprocess,sys
from pathlib import Path

def run(*args):
 cmd=[sys.executable,*map(str,args)]
 print('RUN', ' '.join(cmd),flush=True)
 subprocess.run(cmd,check=True)
def main():
 p=argparse.ArgumentParser();p.add_argument('--charts',action='store_true');p.add_argument('--benchmark',action='store_true',help='Run three repeats (optional)');a=p.parse_args()
 root=Path(__file__).resolve().parent.parent; i=root/'inputs';s=root/'scripts';out=root/'results'
 ext=out/'extraction';b=out/'baseline';pr=out/'proposed';ab=out/'ablation';ev=out/'evaluation'
 for d in (ext,b,pr,ab,ev):d.mkdir(parents=True,exist_ok=True)
 run(i/'extract_tables.py','--pdf',i/'annual_report.pdf','--pages','58-61','--out',ext)
 run(s/'adapter.py','--input',ext/'extract_fragments.json','--output',ext/'raw_from_pdf.csv')
 run(s/'baseline.py','--fragments',ext/'raw_from_pdf.csv','--meta',i/'source_meta.json','--pdf',i/'annual_report.pdf','--outdir',b,'--member6-code',i)
 run(i/'export_csv.py','--statements',b/'statements.json','--pdf',i/'annual_report.pdf','--outdir',b)
 run(i/'merge_tables.py','--fragments',ext/'raw_from_pdf.csv','--meta',i/'source_meta.json','--pdf',i/'annual_report.pdf','--outdir',pr)
 run(i/'export_csv.py','--statements',pr/'statements.json','--pdf',i/'annual_report.pdf','--outdir',pr)
 run(s/'ablation_no_boundary.py','--fragments',ext/'raw_from_pdf.csv','--meta',i/'source_meta.json','--pdf',i/'annual_report.pdf','--outdir',ab,'--member6-code',i)
 run(i/'export_csv.py','--statements',ab/'statements.json','--pdf',i/'annual_report.pdf','--outdir',ab)
 run(s/'check_results.py','--gold-pairs',i/'gold_pairs.csv','--gold-table',i/'gold_consolidated.csv','--gold-trace',i/'gold_trace.csv','--raw-rows',ext/'raw_from_pdf.csv','--baseline',b,'--proposed',pr,'--ablation',ab,'--out',ev)
 if a.charts:run(s/'make_charts.py',root)
 if a.benchmark:run(s/'benchmark.py','--root',root,'--repeats','3')
 print('Done. Evidence under',ev)
if __name__=='__main__':main()
