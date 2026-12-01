#!/usr/bin/env python3
import json,sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root=Path(sys.argv[1]); ev=root/'results'/'evaluation';metrics=json.loads((ev/'metrics.json').read_text())['methods']
names=['Baseline','Constraint-aware','No-boundary ablation'];keys=['baseline','proposed','ablation']
for file,title,vals,ylabel,ylim in [
 ('pair_accuracy.png','Correct merge/split decisions (4 pairs)',[100*metrics[k]['pair_accuracy']['correct']/metrics[k]['pair_accuracy']['total'] for k in keys],'Correct decisions (%)',110),
 ('incorrect_scope_rows.png','Rows assigned to the wrong statement scope',[135-metrics[k]['row_scope_accuracy']['correct'] for k in keys],'Misassigned rows',35)]:
 fig,ax=plt.subplots(figsize=(8.5,4.4));bars=ax.bar(names,vals,width=.58)
 ax.set_title(title,pad=15);ax.set_ylabel(ylabel);ax.set_ylim(0,ylim)
 ax.spines[['top','right']].set_visible(False)
 for bar,v in zip(bars,vals):ax.text(bar.get_x()+bar.get_width()/2,max(.7,bar.get_height()+1),f'{v:.0f}{"%" if ylabel.startswith("Correct") else ""}',ha='center',fontweight='bold')
 fig.text(.02,.02,'Guizhou Moutai 2024 AR pp. 58–61; small case study, not cross-company generalization.',fontsize=9)
 fig.tight_layout(rect=[0,.05,1,1]);fig.savefig(ev/file,dpi=170,bbox_inches='tight');plt.close(fig)
print('Charts created.')
