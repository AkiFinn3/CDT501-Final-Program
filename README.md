# CDT501 Final Program — Cross-page Financial Table Extraction, Merging and Provenance

Reference implementation and evidence package for the CDT501 group report
*“Extraction, Cross-page Merging and Provenance of Financial Tables in Chinese Listed-Company Annual Reports:
The case of Kweichow Moutai’s 2024 annual report”*.

The package re-extracts the source PDF from scratch on every run, then decides whether adjacent table
fragments continue the same statement, merges them, exports CSV/JSON with cell-level provenance,
scores the three methods (baseline / proposed / boundary ablation) and finally re-checks 50 report numbers.

No network access, no downloaded data and no AI service is used at run time.

---

## Run it online (no local installation)

| What | Link |
|---|---|
| **Run the whole pipeline in a browser (Binder, JupyterLab)** | [![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/AkiFinn3/CDT501-Final-Program/HEAD?urlpath=%2Flab) |
| **One-click notebook (Binder)** | https://mybinder.org/v2/gh/AkiFinn3/CDT501-Final-Program/HEAD?urlpath=lab%2Ftree%2FCDT501_Online_Run.ipynb |
| **Run in Google Colab** | https://colab.research.google.com/github/AkiFinn3/CDT501-Final-Program/blob/main/CDT501_Online_Run.ipynb |
| **Automated run + downloadable outputs (GitHub Actions)** | https://github.com/AkiFinn3/CDT501-Final-Program/actions/workflows/run.yml |
| **Latest CI result badge** | ![CI](https://github.com/AkiFinn3/CDT501-Final-Program/actions/workflows/run.yml/badge.svg) |

In Binder or Colab, open `CDT501_Online_Run.ipynb` and run the cells in order; the notebook locates the
code (cloning it if needed, e.g. on Colab), executes `run.py` and prints the measured metrics plus the
50 report-consistency checks. Verified on Binder: Python 3.11.18, pdfplumber 0.11.9, 50/50 checks PASS.
On GitHub Actions, every push re-runs the pipeline and publishes `results/` as a downloadable artifact.

## Run it locally

Requires Python 3.11+ and `pdfplumber==0.11.9` (the package does **not** bundle a Python interpreter;
it is not a standalone .exe).

```bash
python -m pip install -r requirements.txt
python run.py                 # full PDF -> results -> report consistency check
python run.py --charts        # also redraw the two PNG charts (needs requirements-charts.txt)
python run.py --benchmark     # optional new local timing, written into results/
```

On Windows you can also double-click `一键运行.bat` (it locates a suitable Python through `run_windows.ps1`).
`run.py` exits non-zero if extraction, scoring or any report check fails.

## Measured results (fresh run from the original PDF)

| Measure | Baseline | Proposed | Boundary ablation |
|---|---:|---:|---:|
| Correct merge/split decisions (4 relations) | 3/4 | **4/4** | 3/4 |
| Correct relation holdouts (2 relations) | 1/2 | **2/2** | 1/2 |
| False merges | 1 | **0** | 1 |
| Rows placed in the wrong statement scope | 31/135 | **0/135** | 31/135 |
| Exact non-empty amounts on annotated consolidated rows | 97/97 | 97/97 | 97/97 |
| Complete annotated provenance cells | 416/416 | 416/416 | 416/416 |
| Consolidated / parent-company output rows | 104 / 31 | 104 / 31 | 104 / 31 |
| Report consistency checks | 50/50 PASS (all methods) | | |

The improvement over the baseline is concentrated at the **accounting-scope boundary** (a new
parent-company balance sheet starts mid-page), not in amount extraction or provenance.

## Where the outputs are

| Path | Content |
|---|---|
| `results/proposed/合并资产负债表.csv` | 104-row final consolidated balance sheet |
| `results/proposed/母公司资产负债表_片段.csv` | 31-row parent-company statement |
| `results/proposed/merged_statements.csv` | unified 135-row export |
| `results/proposed/cell_trace.csv` | all 540 output cells with page/table/bbox provenance |
| `results/proposed/合并判定日志.csv` | the 4 adjacency decisions and their reasons |
| `results/evaluation/metrics.json` | unified metrics for the three methods |
| `results/report_consistency.json` | the 50 report checks (all PASS in the recorded run) |
| `results/baseline`, `results/ablation` | the two comparison methods |

`historical_results/` holds Member 7’s original outputs (with the original Linux timings and charts);
it is kept for byte-level comparison and **is not** a new measurement on your machine.

## Repository layout

```
run.py                     one-shot entry point (evaluation + report check)
run_windows.ps1 / 一键运行.bat  Windows launcher
scripts/                   adapter, baseline, ablation, evaluator, charts, report verifier
inputs/                    source PDF (pp. 58–61), Member 5 extraction code, Member 6 merge/export code, reference CSVs
results/                   outputs of the latest run
historical_results/        Member 7's recorded run (timings + charts)
evidence/member8/          Member 8's independent-check evidence
evidence/GroupReport_EN.docx   the group report this program was checked against
FILE_SHA256.json           SHA-256 of every delivered file
```

`scripts/adapter.py` only reshapes Member 5’s PDF extraction into Member 6’s input schema;
`scripts/check_results.py` opens the reference CSVs **only after** predictions exist.

## Scope and caveats

- One annual report only: Kweichow Moutai 2024, pp. 58–61, 5 fragments, 4 adjacency relations
  (3 merges, 1 split), 2 relation-level holdout cases that share a fragment with development.
  No claim of cross-company, cross-layout or cross-unit generalisation.
- Reference data cross-checked but **not yet signed off by the human reviewer**; running the
  program cannot replace that sign-off.
- The recorded timings come from the original Linux environment; this package does not promise
  to reproduce the same milliseconds. `--benchmark` writes new local timings instead.
- Only 416 of 548 extracted cells have individual reference annotations (401 with bbox,
  15 intentionally without because they are merged-span placeholders).
- Not designed for scanned/image-only PDFs.

Source document: Kweichow Moutai Co., Ltd. (2025). *2024 annual report*.
https://static.cninfo.com.cn/finalpage/2025-04-03/1222993920.PDF

## 中文速览

本仓库为 CDT501 小组报告对应的**最终整合程序**：从原始年报 PDF 重新抽取 58–61 页表格，判断 5 个片段
是否跨页连续（4 个相邻判定，3 合并 1 分割），合并两张报表并保留 540 个单元格的坐标溯源，随后对
基线 / 改进方法 / 边界消融三种方法评分，并自动核对报告中 50 项数字。

- 在线运行：点击上方 Binder 或 Colab 链接，或查看 GitHub Actions 的运行结果与产物。
- 本地运行：`python -m pip install -r requirements.txt` 后执行 `python run.py`。
- 不联网、不下载数据、不调用 AI 服务；默认输出到 `results/`。
