#!/usr/bin/env python3
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent

def create_doc(language):
 en=language=='en'
 doc=Document();sec=doc.sections[0];sec.top_margin=Inches(.65);sec.bottom_margin=Inches(.65);sec.left_margin=Inches(.72);sec.right_margin=Inches(.72)
 st=doc.styles['Normal'];st.font.name='Aptos' if en else 'Noto Sans CJK SC';st.font.size=Pt(9.4 if en else 10.2);st.font.color.rgb=RGBColor(37,48,60)
 st.paragraph_format.space_after=Pt(5);st.paragraph_format.line_spacing=1.08
 if not en:
  st._element.rPr.rFonts.set(qn('w:eastAsia'),'Noto Sans CJK SC')
 for style_id in ('Heading 1','Heading 2'):
  s=doc.styles[style_id];s.font.name='Aptos' if en else 'Noto Sans CJK SC';s.font.bold=True;s.font.color.rgb=RGBColor(18,64,96)
  s.font.size=Pt(14 if style_id=='Heading 1' else 10.8)
  s.paragraph_format.space_before=Pt(8 if style_id=='Heading 2' else 0);s.paragraph_format.space_after=Pt(4)
  if not en:s._element.rPr.rFonts.set(qn('w:eastAsia'),'Noto Sans CJK SC')
 def p(text):doc.add_paragraph(text)
 def h(text):doc.add_heading(text,level=2)
 doc.add_heading('6. Evidence of Effect' if en else '第六章 效果验证（成员7 中文理解版）',level=1)
 if en:
  h('6.1 Experimental setup')
  p('Evaluation used pp. 58–61 of the Guizhou Moutai 2024 annual report (Guizhou Moutai Co., Ltd., 2025). The PDF extractor regenerated five fragments (137 rows, including two header rows). The candidate ground truth comprises four adjacent-fragment decisions (three merges and one split), 104 consolidated-statement rows, 97 non-empty amount cells, and 416 provenance-annotated cells. Development pairs were M1–M2; M3 and B1 were reserved as relation-level holdout cases. The reference has not yet received Member 8’s independent sign-off.')
  p('All methods used the same newly extracted PDF rows. The baseline, implemented for this evaluation to reproduce Chapter 4 (not supplied as Member 4 code), concatenated consecutive four-column fragments. The proposed method was Member 6’s constraint-aware merge implementation. An ablation suppressed report-title, signature-line and accounting-scope boundary evidence while retaining its other continuation checks. Reference labels were read only during scoring.')
  h('6.2 Metrics and results')
  p('Merge accuracy is correct decisions / four labelled pairs; holdout accuracy uses two pairs. Scope assignment compares the 135 output data rows with the reference fragment scopes. Exact amount matching uses Decimal values keyed by source fragment, row and fiscal-year column (97 non-empty cells). Provenance completeness requires source page, fragment, row, column and an explicit bounding-box status for each of 416 annotated cells.')
 else:
  h('6.1 实验设置')
  p('采用贵州茅台2024年年报第58–61页作为唯一真实案例。5号提取程序从PDF重新得到5个片段、137行（含2行表头）。候选标准答案包含4组相邻关系（3组合并、1组分开）、104行合并表、97个非空金额单元格和416个有溯源标注的单元格。M1、M2为开发关系，M3、B1为关系级留出测试；截至本次实验，8号成员仍未签署独立复核确认。')
  p('基线方法由7号按第4章规则补充实现，直接拼接连续的四列表格（不是4号交付的原程序）。改进方法使用6号真实代码；消融方法只关闭新表标题、签字行和会计范围边界判断，其余连续性规则保留。三者使用同一份PDF重新提取的数据，正确答案仅在评分阶段使用。')
  h('6.2 评价指标和结果')
  p('关系判断正确率以4组关系为分母；留出关系正确率以2组关系为分母。会计范围归属准确率逐行检查135行数据；金额准确率按来源片段、行号和年度列逐一匹配97个非空金额，使用Decimal避免浮点误差。来源完整性检查416个已标注单元格的原始页码、片段、行列号及坐标状态。')
 t=doc.add_table(rows=1,cols=4);t.style='Light Shading Accent 1';t.alignment=WD_TABLE_ALIGNMENT.CENTER
 headers=['Measure','Baseline','Proposed','Ablation'] if en else ['评价指标','基础方法','改进方法','消融实验']
 for cell,txt in zip(t.rows[0].cells,headers):cell.text=txt
 entries=[
  (('Pair accuracy (n=4)','关系判断正确率 (n=4)'),'3/4 (75%)','4/4 (100%)','3/4 (75%)'),
  (('Holdout accuracy (n=2)','留出关系正确率 (n=2)'),'1/2 (50%)','2/2 (100%)','1/2 (50%)'),
  (('False merges','错误合并组数'),'1','0','1'),
  (('Misassigned scope rows','错误会计范围归属行数'),'31','0','31'),
  (('Exact non-empty amounts','非空金额精确匹配'),'97/97','97/97','97/97'),
  (('Cell provenance completeness','单元格来源字段完整率'),'416/416','416/416','416/416'),
 ]
 for (a,b),x,y,z in entries:
  cells=t.add_row().cells
  for c,txt in zip(cells,[a if en else b,x,y,z]):c.text=txt
 for row in t.rows:
  for cell in row.cells:
   cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
   for para in cell.paragraphs:
    para.paragraph_format.space_after=Pt(0);para.paragraph_format.space_before=Pt(0)
    for run in para.runs:run.font.size=Pt(8.2 if en else 9)
 doc.add_paragraph('Table 6-1. Actual comparison on the four labelled fragment pairs.' if en else '表6-1：四组真实标注关系的实验对比。').style='Caption'
 if en:
  h('6.3 Error analysis and ablation')
  p('The baseline incorrectly merged p061_t1 and p061_t2, despite the latter introducing the parent-company balance sheet. This contaminated the consolidated statement with 31 parent-company rows. The proposed method identified the new statement boundary and exported 104 consolidated rows plus 31 separate parent-company rows. Removing the boundary checks reproduced the same false merge, identifying the boundary mechanism as decisive in this case. Amount extraction did not improve: all methods retained 97/97 non-empty values and 111/111 empty amount cells in the consolidated reference. Of its 416 traced cells, 401 had accurate independent bounding boxes and 15 were explicitly unboxed merged-cell placeholders.')
  h('6.4 Reproducibility and limitations')
  p('Three repeated decision-plus-export trials (Linux, Python 3.13.5, pdfplumber 0.11.9) produced byte-identical outputs: baseline 2.823 ± 0.188 s and proposed 2.806 ± 0.030 s (mean ± sample SD). The 0.017-s mean difference is not a demonstrated speed advantage. PDF extraction time is excluded from both timings. Only one report, four pair decisions and two relation-level holdouts were available; the holdout shares a left fragment with development data. No cross-company, unit-conflict or layout-generalization claim is justified. Final interpretation is conditional on independently freezing the reference labels.')
 else:
  h('6.3 失败案例与消融结果')
  p('基础方法将p061_t1与p061_t2错误拼接，原因是后者虽然开始了新的母公司资产负债表，但仍使用相同四列表头。结果共有31行母公司数据被错放进合并资产负债表。改进方法检测新标题，输出104行合并表和31行独立母公司表；关闭边界规则后再次产生同样误拼，说明本案例的主要改进来自新报表边界识别。注意：97个非空金额和111个金额空值在三种方法中完全一致，不能说改进方法提高了金额识别。416个参考溯源格中401格有准确独立bbox、15格是明确标识的跨列合并占位。')
  h('6.4 可复现性和研究局限')
  p('在Linux / Python 3.13.5 / pdfplumber 0.11.9环境下，将“判断+导出”重复运行3次，输出字节一致。Baseline平均2.823±0.188秒，改进方法2.806±0.030秒（均值±样本标准差），0.017秒差距不足以证明速度优势；这些计时不包含PDF提取。数据仅来自一份年报、4组关系，留出集仅2组且与开发集共享左侧片段；没有验证跨公司、跨单位或不同PDF版式，因此不能宣称普遍准确率100%。参考答案仍等待8号确认。')
 if not en:
  h('给小组长的交付备注')
  p('正式英文小组报告直接使用英文稿的第6节并入现有八章结构；“Baseline由成员7按规则复现”“候选参考答案尚待8号复核”两项须保留。若4号后来交付真实baseline.py，应重新运行并更新比较表，不可将此基线冒充4号原程序。')
 path=ROOT/('Section6_Evidence_of_Effect_EN.docx' if en else '第六章_效果验证_中文版.docx');doc.save(path);print('saved',path)

if __name__=='__main__':
 create_doc('en');create_doc('zh')
