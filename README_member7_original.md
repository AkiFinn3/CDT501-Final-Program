# CDT501 · Member 7 | Evaluation and Reproducibility

**Role:** Member 7 (responsible for report Section **6**, Evidence of Effect). This is not the group's Section 7 (Human Decisions).

## Deliverables

- `Section6_Evidence_of_Effect_EN.docx` — a one-page English report section ready for integration into the group report.
- `第六章_效果验证_中文版.docx` — matching Chinese explanation with handover caveats.
- `scripts/check_results.py` — independent comparison of prediction outputs with candidate gold labels; produces denominators, pairwise decisions, numeric checks, row-scope checks, and provenance checks.
- `scripts/baseline.py` — Member 7's explicit reimplementation of the sequential-concatenation baseline described in Chapter 4 (Member 4 did **not** provide their own executable baseline).
- `scripts/ablation_no_boundary.py` — removal of title/signature/scope-boundary clues while keeping other continuity evidence.
- `scripts/adapter.py` — connects Member 5's PDF-derived JSON directly to Member 6's original input CSV schema, with no gold data used.
- `scripts/run_evaluation.py` — full PDF-to-results reproduction.
- `scripts/benchmark.py` — three isolated decision+export timing repeats.
- `results/evaluation/` — metrics, pair, row and trace comparisons, failure cases, timing records, two presentation-ready PNG charts.
- `inputs/` — source PDF, original Member 5 extraction and Member 6 merge/export code (unaltered), reference CSV and metadata.

## Run

Requires Python 3.11+ and pdfplumber, Matplotlib for charts:

```bash
python -m pip install 'pdfplumber==0.11.9' matplotlib
python scripts/run_evaluation.py
# Optional new timing measurements (three repeats):
python scripts/run_evaluation.py --benchmark
```

Runs 1) Member 5 extraction from **original PDF**; 2) format adapter; 3) simple baseline; 4) unmodified Member 6 proposed method; 5) boundary ablation; 6) common export; 7) independent evaluator; 8) charts. **The candidate gold CSV files are opened only at step 7**, not for making predictions.

Main results in `results/evaluation/metrics.json` and `pair_comparisons.csv`.

## Results of these runs

| Measure | Baseline | Proposed | Boundary ablation |
|---|---:|---:|---:|
| Correct merge/split predictions | 3/4 | 4/4 | 3/4 |
| Correct relation holdouts | 1/2 | 2/2 | 1/2 |
| False merges | 1 | 0 | 1 |
| Rows placed in wrong statement scope | 31/135 | 0/135 | 31/135 |
| Exact non-empty financial amounts (annotated consolidated rows) | 97/97 | 97/97 | 97/97 |
| Complete annotated provenance cells | 416/416 | 416/416 | 416/416 |

**What improved:** accounting-scope boundary detection, not original amount extraction or provenance. The 31 contaminated rows are from the parent-company table and remain independently accounted for in the proposed method.

**Benchmark:** Linux / Python 3.13.5 / pdfplumber 0.11.9; three repeats, decision+export only (PDF extraction excluded): baseline mean 2.823 s (sample SD 0.188); proposed mean 2.806 s (sample SD 0.030). The ~0.017-s gap is not meaningful evidence of a speed improvement. Repeat-output files were byte-identical within each method.

## Scope and caveats

- **Member 8's gold-label independent verification is PENDING.** These are real computations against a *candidate*, not formally frozen, reference. Rerun if the gold changes.
- Test cases come from one annual report: 5 fragments, 4 adjacency decisions (3 merge / 1 split); only 2 relation-level held-out cases; shared fragment across development and holdout. Do not claim cross-company, across-layout, or cross-unit generalization.
- Only 416/548 original PDF cells have individual gold text + origin annotations. Of the 416, 401 have independent bbox and 15 are intentionally missing because they are merged-span placeholders. The remaining 132 cells are outside cell-level gold coverage.
- All methods use the *same* Member 6 assembly/export functions, minimizing output-format and trace differences. The baseline uses a separately authored simple merge-decision logic; it is **not** Member 4's submitted program.
- The ablation is a research-only switch implemented in the Member 7 wrapper, without editing Member 6's source file.
- The group still needs Member 8's three **real** AI agent failure incidents; this work does not invent or claim those.
- Reference: Guizhou Moutai Co., Ltd. (2025). *2024 annual report*. https://static.cninfo.com.cn/finalpage/2025-04-03/1222993920.PDF

## Expected handoff to group leader

Integrate English Section 6 into the eight-section group report. Use `pair_comparisons.csv`, `failure_cases.csv`, `metric_summary.csv` and both PNGs in presentation or project evidence. Ensure Member 8 signs off the gold data and compare with Member 4's actual `baseline.py` if submitted later; if so, rerun and revise conclusions.
