#!/usr/bin/env python3
"""Ablation: disable B1/B2/B3 title/signature/scope-boundary evidence only.
Leave column/header/page/closing checks intact. No gold labels consulted.
"""
import argparse,sys,json,re
from pathlib import Path

def main():
 p=argparse.ArgumentParser()
 for a in ('fragments','meta','pdf','outdir','member6-code'):p.add_argument('--'+a,required=True)
 a=p.parse_args();sys.path.insert(0,a.member6_code)
 import merge_tables as m
 import pdfplumber
 frags=m.read_fragments(Path(a.fragments),Path(a.meta));decisions=[]
 with pdfplumber.open(a.pdf) as pdf:
  lines=m.pdf_lines_provider(pdf,{})
  m.attach_page_context(lines,frags)
  orig_gap=m.gap_lines
  def no_boundary_gap(provider,left,right):
   return [ln for ln in orig_gap(provider,left,right) if not m.classify_title(ln['text']) and not m.SIGNATURE_RE.match(re.sub(r'\s+','',ln['text']))]
  m.gap_lines=no_boundary_gap
  for idx in range(len(frags)-1):
   left,right=frags[idx],frags[idx+1]
   statement_start=frags[0]
   for j in range(idx):
    if decisions[j].decision!='merge':statement_start=frags[j+1]
   established=m.normalize_header(statement_start.rows[statement_start.header_row_index]) if statement_start.header_row_index is not None else None
   scope=statement_start.own_scope
   unit=next((f.unit for f in frags[:idx+1] if f.unit),None)
   curr=next((f.currency for f in frags[:idx+1] if f.currency),None)
   title0,scope0=right.own_title,right.own_scope
   right.own_title=None;right.own_scope=None
   try:d=m.decide_pair(lines,left,right,established,scope,unit,curr)
   finally:right.own_title=title0;right.own_scope=scope0
   decisions.append(d)
  m.gap_lines=orig_gap
 statements=m.build_statements(frags,decisions,'MOUTAI_2024_AR','https://static.cninfo.com.cn/finalpage/2025-04-03/1222993920.PDF')
 output=Path(a.outdir);output.mkdir(parents=True,exist_ok=True)
 j={'document_id':'MOUTAI_2024_AR','generated_by':'member7 ablation: B1/B2/B3 boundary signals disabled','source_url':'https://static.cninfo.com.cn/finalpage/2025-04-03/1222993920.PDF','fragments':[{'fragment_id':f.fragment_id,'page':f.page,'table_number':f.table_number,'bbox':list(f.bbox)} for f in frags],'pairs':[{'left':d.left.fragment_id,'right':d.right.fragment_id,'decision':d.decision,'rule':d.rule,'reason':d.reason} for d in decisions],'statements':statements}
 (output/'statements.json').write_text(json.dumps(j,ensure_ascii=False,indent=2),encoding='utf-8')
 print('Ablation predictions:',[(d.left.fragment_id,d.right.fragment_id,d.decision) for d in decisions]);print('statements',len(statements))
if __name__=='__main__':main()
