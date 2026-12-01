#!/usr/bin/env python3
"""Independent member-7 evaluator. Gold data are read ONLY here, after predictions.
Produces per-case audit CSV and denominator-explicit evaluation metrics.
"""
import argparse, csv, json, re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

def readcsv(p):
 with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def writecsv(p,rows,fields):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def text_norm(s):return re.sub(r'\s+','',(s or '').strip())
def dec(s):
 t=(s or '').replace(',','').replace(' ','').replace('\n','').strip()
 if not t:return None
 try:return Decimal(t)
 except InvalidOperation:return ('INVALID',t)
def get_pairs(folder):
 j=json.loads((Path(folder)/'statements.json').read_text(encoding='utf-8'))
 return {(x['left'],x['right']):x['decision'] for x in j['pairs']}

def main():
 ap=argparse.ArgumentParser();
 for a in ('gold-pairs','gold-table','gold-trace','raw-rows','baseline','proposed','out'):
  ap.add_argument('--'+a,required=True)
 ap.add_argument('--ablation',default=None)
 args=ap.parse_args();out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
 expected=readcsv(args.gold_pairs); ref=readcsv(args.gold_table); trace_ref=readcsv(args.gold_trace);raw=readcsv(args.raw_rows)
 tags=['baseline','proposed']+(['ablation'] if args.ablation else [])
 pairs={tag:get_pairs(getattr(args,tag)) for tag in tags}
 compared=[]
 for idx,rec in enumerate(expected):
  left,right=rec['左表格块'],rec['右表格块']; gold='merge' if rec['应合并']=='1' else 'split'
  # dev/test assignment from Chapter 3; not an independent-company test
  split='development' if idx<2 else 'heldout_relation'
  r={'case':f"{'M'+str(idx+1) if gold=='merge' else 'B1'}",'split':split,'left':left,'right':right,'gold':gold,'basis':rec['核对依据']}
  for tag in tags:
   pred=pairs[tag].get((left,right),'MISSING');r[f'{tag}_prediction']=pred;r[f'{tag}_correct']=int(pred==gold)
  compared.append(r)
 writecsv(out/'pair_comparisons.csv',compared,['case','split','left','right','gold']+[k for tag in tags for k in (f'{tag}_prediction',f'{tag}_correct')]+['basis'])
 by_key={(r['表格块ID'],r['块内行号']):r for r in ref}
 assert len(by_key)==104,'Unexpected/duplicate reference keys'
 by_cell={(r['表格块ID'],r['块内行号'],r['列序号']):r for r in trace_ref}
 assert len(by_cell)==416,'Unexpected/duplicate trace keys'
 metrics={'dataset':{'gold_pair_count':len(expected),'reference_consolidated_rows':len(ref),'reference_trace_cells':len(trace_ref),'raw_fragment_rows':len(raw),'gold_status':'candidate; member8 independent freeze pending'},'methods':{}}
 trace_compare=[]; rows_compare=[]; failures=[]
 for tag in tags:
  results=Path(getattr(args,tag)); actual=readcsv(results/'merged_statements.csv');cellrows=readcsv(results/'cell_trace.csv')
  actual_by_key={(r['表格块ID'],r['块内行号']):r for r in actual}
  actual_tr={(r['table_id'],r['row_in_table'],r['column_id']):r for r in cellrows}
  if len(actual_by_key)!=len(actual): raise ValueError(f'{tag}: duplicate source row keys')
  if len(actual_tr)!=len(cellrows): raise ValueError(f'{tag}: duplicate source cell keys')
  correct_scope=0;row_source_ok=0;consol_rows=0
  ref_fragment_ids={r['表格块ID'] for r in ref}
  for a in actual:
   expected_scope='consolidated' if a['表格块ID'] in ref_fragment_ids else 'parent'
   actual_scope='consolidated' if a['会计范围']=='合并报表' else ('parent' if a['会计范围']=='母公司报表' else 'unknown')
   correct_scope+=(expected_scope==actual_scope)
   row_source_ok+=all(a.get(x,'') for x in ('原始页码','表格块ID','块内行号','来源URL'))
   consol_rows+=(actual_scope=='consolidated')
   if expected_scope!=actual_scope:failures.append({'method':tag,'type':'scope_contamination','source_key':a['表格块ID']+':'+a['块内行号'],'detail':f"Expected {expected_scope}; labelled {actual_scope}; item={a['项目']}"})
  row_exact=0;amount_ok=0;amount_count=0;null_ok=0;null_count=0
  for k,reference in by_key.items():
   act=actual_by_key.get(k)
   same=bool(act) and all(text_norm(reference[x])==text_norm(act[x]) for x in ('项目','附注'))
   row_exact+=bool(same)
   if not same:failures.append({'method':tag,'type':'reference_row_mismatch','source_key':':'.join(k),'detail':'Missing row, item or note mismatch'})
   for y in ('2024年12月31日','2023年12月31日'):
    rval=dec(reference[y]); aval=dec(act[y]) if act else ('MISSING',None)
    if rval is None:
     null_count+=1;null_ok+=(aval is None)
    else:
     amount_count+=1;amount_ok+=(same and aval==rval)
     if not (same and aval==rval):failures.append({'method':tag,'type':'amount_mismatch','source_key':':'.join(k),'detail':f"{y}: expected {rval}, actual {aval}"})
   if tag=='proposed':
    rows_compare.append({'source_key':':'.join(k),'row_correct':int(bool(same)),'amount_2024_correct':int(dec(reference['2024年12月31日'])==dec(act['2024年12月31日']) if act else False),'amount_2023_correct':int(dec(reference['2023年12月31日'])==dec(act['2023年12月31日']) if act else False),'page':reference['原始页码']})
  tr_match=0;bb_present=0;bb_match=0;missing_legitimate=0;cells_complete=0;trace_text_good=0
  for key,refcell in by_cell.items():
   tr=actual_tr.get(key)
   is_complete=bool(tr) and all(tr.get(field,'') for field in ('page','table_id','row_in_table','column_id','statement_id')) and tr.get('bbox_available') in ('0','1')
   cells_complete+=bool(is_complete)
   txgood=bool(tr) and text_norm(refcell['原始单元格文字'])==text_norm(tr['raw_text'])
   trace_text_good+=bool(txgood)
   ref_bbox=[refcell[x] for x in ('x0','top','x1','bottom')]
   valid_ref=all(ref_bbox)
   if valid_ref:
    bb_present+=1
    try:
     vals=[float(x) for x in tr['bbox'].split(',')] if tr and tr['bbox'] else []
     good=len(vals)==4 and max(abs(x-float(y)) for x,y in zip(vals,ref_bbox))<=0.5
    except ValueError:good=False
    bb_match+=good
   else:
    missing_legitimate+=1
    good=bool(tr) and tr['bbox_available']=='0' and not tr['bbox']
   tr_match+=(is_complete and txgood and good and tr['page']==refcell['原始页码'])
   if tag=='proposed':trace_compare.append({'source_key':':'.join(key),'text_match':int(txgood),'complete_metadata':int(bool(is_complete)),'bbox_match_or_intentionally_absent':int(bool(good))})
  rp=[r for r in compared if r['split']=='heldout_relation']
  ok=sum(x[f'{tag}_correct'] for x in compared)
  matrix=Counter((r['gold'],r[f'{tag}_prediction']) for r in compared)
  metrics['methods'][tag]={
   'pair_accuracy':{'correct':ok,'total':len(compared)},
   'heldout_pair_accuracy':{'correct':sum(x[f'{tag}_correct'] for x in rp),'total':len(rp)},
   'false_merges':matrix[('split','merge')],'missed_merges':sum(r['gold']=='merge' and r[f'{tag}_prediction']!='merge' for r in compared),
   'row_scope_accuracy':{'correct':correct_scope,'total':len(actual)},
   'consolidated_output_rows':consol_rows,'expected_consolidated_rows':len(ref),
   'reference_row_exact':{'correct':row_exact,'total':len(ref)},
   'nonempty_amount_exact':{'correct':amount_ok,'total':amount_count},
   'blank_amount_preserved':{'correct':null_ok,'total':null_count},
   'row_source_completeness':{'correct':row_source_ok,'total':len(actual)},
   'reference_cell_source_completeness':{'correct':cells_complete,'total':len(trace_ref)},
   'reference_cell_rawtext_and_bbox':{'correct':tr_match,'total':len(trace_ref)},
   'reference_cell_rawtext':{'correct':trace_text_good,'total':len(trace_ref)},
   'non_null_ref_bbox_accuracy':{'correct':bb_match,'total':bb_present},
   'intentional_no_bbox_ref_cells':missing_legitimate,
   'all_output_bbox_available':{'correct':sum(r['bbox_available']=='1' for r in cellrows),'total':len(cellrows)}
  }
 writecsv(out/'row_comparisons_proposed.csv',rows_compare,['source_key','row_correct','amount_2024_correct','amount_2023_correct','page'])
 writecsv(out/'trace_comparisons_proposed.csv',trace_compare,['source_key','text_match','complete_metadata','bbox_match_or_intentionally_absent'])
 writecsv(out/'failure_cases.csv',failures,['method','type','source_key','detail'])
 (out/'metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding='utf-8')
 measures=[]
 for tag,items in metrics['methods'].items():
  for name,v in items.items():
   if isinstance(v,dict): measures.append({'method':tag,'metric':name,'correct':v['correct'],'total':v['total'],'rate':round(v['correct']/v['total'],6) if v['total'] else ''})
   else: measures.append({'method':tag,'metric':name,'correct':v,'total':'','rate':''})
 writecsv(out/'metric_summary.csv',measures,['method','metric','correct','total','rate'])
 for tag,items in metrics['methods'].items():
  print('\n',tag)
  for k in ('pair_accuracy','heldout_pair_accuracy','row_scope_accuracy','nonempty_amount_exact','reference_cell_source_completeness','reference_cell_rawtext_and_bbox'):
   print(k,items[k])
  print('false merges',items['false_merges'],'contaminated rows',sum(f['method']==tag and f['type']=='scope_contamination' for f in failures))
 print('\nAll outputs:',out)
if __name__=='__main__':main()
