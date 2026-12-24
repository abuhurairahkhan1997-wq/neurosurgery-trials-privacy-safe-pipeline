# Neurosurgery Clinical Trials: Privacy-Safe Analysis Pipeline

A descriptive analysis pipeline for 1,953 neurosurgery studies registered on
ClinicalTrials.gov, built with a **privacy-safe workflow**: the pipeline was
developed and tested **only on synthetic data**, then run **locally** on the
real data. The same method works for confidential company or clinical data.

## Why this project
Analysts often cannot share real data with colleagues, contractors or AI tools.
This project shows a complete, auditable way to build analysis code without
exposing the real records.

## Workflow (10 steps)
| Step | What was done |
|---|---|
| 1 | Real data stored outside cloud sync, read-only, with a SHA-256 checksum |
| 2 | Profiled locally; columns replaced by aliases (column_001 ...) |
| 3 | Shareable metadata reviewed for leaks before any sharing |
| 4 | Synthetic data generated (seed 42) |
| 5 | Synthetic data validated and refined (dates, multi-values, magnitudes) |
| 6 | Pipeline built and tested on synthetic data only |
| 7 | Same pipeline run locally on the real data (checksum verified) |
| 8 | Safe debugging drill: real values hidden from error messages |
| 9 | Final QA: privacy, security, accuracy, reproducibility |
| 10 | Published: code, synthetic data and synthetic outputs only |

## Quick start
1. Create an environment: python -m venv .venv
2. Activate it: .venv\Scripts\activate (macOS/Linux: source .venv/bin/activate)
3. Install packages: pip install -r requirements.txt
4. Run: python pipeline.py --mode synthetic

Expected: 12 tables and 3 figures in outputs_pipeline_synthetic/.

## What the pipeline produces
Data-quality checks; studies by status, study type, phase, start year, sponsor
class; enrolment median and IQR by phase and enrolment type; top conditions,
intervention types and countries; countries per study.
**The synthetic outputs use fictional categories ("Category B") and do not
describe real trials.** Study-level real data stays private.

## Key findings (real data)
Released after a manual output check: aggregated counts only, counts below 5
suppressed, no study-level details.
- 1,953 neurosurgery studies analysed
- Most common status: COMPLETED (906 studies, 46.4%)
- Start years 2002-2027 (years with at least 5 studies); busiest year 2026 (154 studies)
- Most common phase (studies with a phase listed): PHASE4 (198 studies)
- Median enrolment in that phase: 74 participants (IQR 42.5-124.8)
- Most studied condition: Parkinson Disease (159 studies)
- Studies listing 2 or more countries: 46 (2.4%)

## Privacy safeguards
- Column aliases only; free-text columns (titles, links) never analysed
- Counts below 5 shown as "<5" and left out of figures
- Real-mode errors replaced by a sanitised report (safe_errors.py)
- Built-in leak checks; git allowlist in .gitignore

## Quality assurance
qa_check.py gave 30 PASS, 8 REVIEW, 4 FAIL. An independent recount matched
the pipeline on both synthetic and real data, and re-runs were identical.
Every REVIEW and FAIL item has a written decision in QA_DECISIONS.txt.

## What is NOT in this repository
Real data, real outputs and private files (PRIVATE_* column mapping and data
dictionary). Scripts that compare against real data (validate_synthetic.py,
refine_synthetic.py, review_metadata.py, qa_check.py, step1 to step4) need your
own file at data/raw/YOUR_REAL_FILE.csv and the private mapping created by
step1_profiler.py.

## Limitations
- Descriptive statistics only; no hypothesis tests or causal claims
- Synthetic data copies structure and rough distributions, not real relationships
- Primary small-count suppression only (no secondary suppression)
- Combined phases (e.g. Phase 1 / Phase 2) are treated as their own category
- Registry data quality depends on what sponsors report; recent and future start dates are often planned dates, and some enrolment figures are estimates

## Built with
[privacy-safe-analysis-kit](https://github.com/abuhurairahkhan1997-wq/privacy-safe-analysis-kit)
(Python, pandas, matplotlib). Code was drafted with an AI assistant (Claude)
and reviewed and run by the author; real-data tables and figures were never shared.

## Author
**Pathan Abu Hurairah Rahman**, MSc Bioinformatics (University of Liverpool)
[LinkedIn](https://www.linkedin.com/in/pathan-abuhurairah-rahman-1997-khan)

## Licence
MIT. Data source: ClinicalTrials.gov (U.S. National Library of Medicine).
