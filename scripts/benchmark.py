#!/usr/bin/env python3
"""3 isolated repeats: identical PDF/extracted input, baseline and proposed pipelines.
Benchmark duration is descriptive, not evidence of a statistical speed improvement.
"""
import argparse,csv,subprocess,sys,time,json,platform,statistics,hashlib
from pathlib import Path

def run(cmd):
 t=time.perf_counter(); r=subprocess.run(cmd,text=True,capture_output=True)
 if r.returncode:raise RuntimeError('Command failed: '+repr(cmd)+'\n'+r.stdout+'\n'+r.stderr)
 return time.perf_counter()-t

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--root',required=True);ap.add_argument('--repeats',type=int,default=3)
 a=ap.parse_args();base=Path(a.root);i=base/'inputs';res=base/'results';s=base/'scripts';d=res/'bench_trials';d.mkdir(parents=True,exist_ok=True)
 extracted=res/'extraction'/'raw_from_pdf.csv'
 data=[]; hashes={}
 for round_idx in range(a.repeats):
  for method in (('baseline','proposed') if round_idx%2==0 else ('proposed','baseline')):
   out=d/f'{method}_{round_idx+1}';out.mkdir(exist_ok=True)
   if method=='baseline':
    first=[sys.executable,str(s/'baseline.py'),'--fragments',str(extracted),'--meta',str(i/'source_meta.json'),'--pdf',str(i/'annual_report.pdf'),'--member6-code',str(i),'--outdir',str(out)]
   else:
    first=[sys.executable,str(i/'merge_tables.py'),'--fragments',str(extracted),'--meta',str(i/'source_meta.json'),'--pdf',str(i/'annual_report.pdf'),'--outdir',str(out)]
   secs1=run(first)
   secs2=run([sys.executable,str(i/'export_csv.py'),'--statements',str(out/'statements.json'),'--pdf',str(i/'annual_report.pdf'),'--outdir',str(out)])
   filehash=sha(out/'merged_statements.csv')
   hashes.setdefault(method,set()).add(filehash)
   data.append({'run':round_idx+1,'method':method,'decision_seconds':round(secs1,4),'export_seconds':round(secs2,4),'total_seconds':round(secs1+secs2,4),'result_sha256':filehash})
 info={}
 for method in ('baseline','proposed'):
  vals=[r['total_seconds'] for r in data if r['method']==method]
  info[method]={'runs':len(vals),'mean_seconds':round(statistics.mean(vals),4),'sd_seconds':round(statistics.stdev(vals),4) if len(vals)>1 else None,'min_seconds':round(min(vals),4),'max_seconds':round(max(vals),4),'byte_identical_outputs':len(hashes[method])==1}
 summary={'environment':{'platform':platform.platform(),'python':platform.python_version(),'pdfplumber':__import__('pdfplumber').__version__,'shared_input':'same PDF-extracted 137 raw rows','scope':'decision + export only; PDF extraction excluded'},'summary':info}
 with (res/'evaluation'/'benchmark_times.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
 (res/'evaluation'/'benchmark_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
