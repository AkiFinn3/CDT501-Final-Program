#!/usr/bin/env python3
"""Simple four-column sequential concatenation baseline specified in Chapter 4.
Uses the same Member 6 row assembly and export pipeline for fair comparison,
but bypasses its constraint-aware decision rules. Reads no gold/reference data.
"""
import argparse, json, sys
from pathlib import Path

def main():
 p=argparse.ArgumentParser()
 for v in ('fragments','meta','pdf','outdir','member6-code'):
  p.add_argument('--'+v,required=True)
 p.add_argument('--source-url',default='https://static.cninfo.com.cn/finalpage/2025-04-03/1222993920.PDF')
 args=p.parse_args()
 sys.path.insert(0,args.member6_code)
 from merge_tables import read_fragments, attach_page_context, pdf_lines_provider, PairDecision, build_statements
 import pdfplumber
 frags=read_fragments(Path(args.fragments),Path(args.meta))
 # same PDF-based title/unit context as proposed; only the pair decision differs
 with pdfplumber.open(args.pdf) as pdf:
  attach_page_context(pdf_lines_provider(pdf,{}),frags)
 decisions=[]
 for left,right in zip(frags,frags[1:]):
  decisions.append(PairDecision(left=left,right=right,decision='merge',rule='baseline_sequential_4column',reason='All consecutive four-column fragments concatenated, ignoring new titles and accounting scope.'))
 statements=build_statements(frags,decisions,'MOUTAI_2024_AR',args.source_url)
 payload={'document_id':'MOUTAI_2024_AR','source_url':args.source_url,'generated_by':'chapter4_baseline_reference (simple sequential concatenation)','fragments':[{'fragment_id':f.fragment_id,'page':f.page,'table_number':f.table_number,'bbox':list(f.bbox)} for f in frags], 'pairs':[{'left':x.left.fragment_id,'right':x.right.fragment_id,'decision':x.decision,'rule':x.rule,'reason':x.reason} for x in decisions],'statements':statements}
 out=Path(args.outdir);out.mkdir(parents=True,exist_ok=True)
 (out/'statements.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
 print(f"Baseline: {len(decisions)} merge predictions, {len(statements)} statement(s), {sum(len(s['rows']) for s in statements)} rows")
if __name__=='__main__':main()
