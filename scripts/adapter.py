#!/usr/bin/env python3
"""Convert Member 5's genuine PDF-extraction JSON into Member 6's raw-rows input.
Independent of reference/gold labels. Keeps original text, order, and blanks.
"""
import argparse, csv, json
from pathlib import Path

COLS=['来源页码','表格块ID','块内行号','原始列1','原始列2','原始列3','原始列4']
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();j=json.loads(Path(args.input).read_text(encoding='utf-8'))
    rows=[]
    for frag in j['fragments']:
        for row in frag['rows']:
            vals={f'原始列{i}':'' for i in range(1,5)}
            for c in row['cells']:
                vals[f"原始列{int(c['column_id'])}"]=c.get('raw_text') or ''
            rows.append({'来源页码':frag['page'],'表格块ID':frag['table_id'], '块内行号':row['row_no'],**vals})
    dst=Path(args.output);dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=COLS);w.writeheader();w.writerows(rows)
    print(f'Converted {len(rows)} extracted rows; no reference table was accessed.')
if __name__=='__main__':main()
