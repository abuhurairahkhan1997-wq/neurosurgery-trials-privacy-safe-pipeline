"""Step 9: final QA - privacy, security, scientific accuracy, reproducibility.

Run locally, in the workspace, after Steps 6-7. Prints and saves only check
names, counts and PASS / REVIEW / FAIL - never data values.
REVIEW means a person must look and decide; it is not a pass.
"""
import csv
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

import pandas as pd

import pipeline as p

PUBLISH = ["pipeline.py", "drill_error.py", "validate_synthetic.py",
           "refine_synthetic.py", "review_metadata.py", "qa_check.py"]
PROVENANCE_SHA = "01AE1D7206DB2F40A88EEB68711F36C2BC5B41B42CEEF693666815AB81890993"
DATE_RE = re.compile(r"\d{4}-\d{2}(-\d{2})?")
results = []


def check(area, name, ok, detail="", review=False):
    status = "PASS" if ok else ("REVIEW" if review else "FAIL")
    results.append(f"{status:6s} | {area:15s} | {name}{'  (' + str(detail) + ')' if detail != '' else ''}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest().upper()


def folder_hash(folder):
    return {f.name: sha256(f) for f in sorted(Path(folder).glob("*.csv"))}


mapping = json.loads(p.MAPPING.read_text(encoding="utf-8"))["columns"]
real_names = [v["name"] for v in mapping.values()]
alias_of = {v["name"]: k for k, v in mapping.items()}


def read_rows(mode):
    """Plain csv reader, independent of the pandas pipeline; keys are aliases."""
    path = p.REAL_DATA if mode == "real" else p.SYN_DATA
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if mode == "real":
        rows = [{alias_of.get(k, k): v for k, v in r.items()} for r in rows]
    return rows


def norm(v):
    v = (v or "").strip()
    return None if v.lower() in p.MISSING else v


real_rows = read_rows("real")
real_values = {str(v).strip().lower() for r in real_rows for v in r.values()
               if v and len(v.strip()) >= 8 and not DATE_RE.fullmatch(v.strip())}

# ---------- PRIVACY ----------
syn = pd.read_csv(p.SYN_DATA, dtype=str, keep_default_na=False)
real_tuples = {tuple(r.get(c, "") for c in syn.columns) for r in real_rows}
copies = sum(tuple(row) in real_tuples for row in syn.itertuples(index=False))
check("privacy", "real rows copied into synthetic data", copies == 0, copies)
syn_values = {v.strip().lower() for c in syn.columns for v in syn[c] if len(v.strip()) >= 8 and not DATE_RE.fullmatch(v.strip())}
check("privacy", "real text values (8+ chars) in synthetic data", not (syn_values & real_values), len(syn_values & real_values))
syn_tables = " ".join(f.read_text(encoding="utf-8").lower()
                      for f in Path("outputs_pipeline_synthetic/tables").glob("*.csv"))
hits = sum(1 for v in real_values if v in syn_tables)
check("privacy", "real text values in synthetic outputs", hits == 0, hits)
for f in PUBLISH:
    if not Path(f).exists():
        check("privacy", f"{f} present for publishing", False, "missing")
        continue
    code = Path(f).read_text(encoding="utf-8")
    low = code.lower()
    vals = sum(1 for v in real_values if v in low)
    check("privacy", f"{f}: real data values in code", vals == 0, vals)
    names = sum(1 for n in real_names if re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", code, re.I))
    check("privacy", f"{f}: real column names as words in code", names == 0, f"{names} names", review=True)
    path_hit = ("secure" + "data") in low  # written in two parts so this file does not flag itself
    check("privacy", f"{f}: local folder path in code", not path_hit, "replace before publishing" if path_hit else "", review=True)

# ---------- SECURITY ----------
check("security", "raw file SHA-256 matches provenance", sha256(p.REAL_DATA) == PROVENANCE_SHA)
check("security", "raw file is read-only", not os.access(p.REAL_DATA, os.W_OK))
check("security", "workspace is outside OneDrive", "onedrive" not in str(Path.cwd()).lower())
ignore = Path(".gitignore").read_text(encoding="utf-8").splitlines() if Path(".gitignore").exists() else []
for pattern in ["outputs_pipeline_real/", "PRIVATE_*", "profiler_output/", "*.csv"]:
    check("security", f".gitignore blocks {pattern}", pattern in [line.strip() for line in ignore])
private = [f for f in Path(".").rglob("PRIVATE_*") if ".venv" not in f.parts]
outside = [f for f in private if f.parent.name not in ("profiler_output", "outputs_real", "outputs_pipeline_real")]
check("security", "PRIVATE_* files only in private folders", not outside, f"{len(private)} found, {len(outside)} elsewhere")

# ---------- SCIENTIFIC ACCURACY (independent recount, both modes) ----------
for mode in ["synthetic", "real"]:
    rows = read_rows(mode)
    tdir = Path(f"outputs_pipeline_{mode}/tables")
    q = pd.read_csv(tdir / "01_data_quality.csv", dtype=str)
    check("accuracy", f"{mode}: row count matches", int(q.loc[q["check"] == "rows", "value"].iloc[0]) == len(rows))

    def compare(table, label, counts):
        t = pd.read_csv(tdir / table, dtype=str, keep_default_na=False)
        bad = 0
        for _, r in t.iterrows():
            true = counts.get(r[label], 0)
            shown = r["studies"]
            bad += not ((shown == f"<{p.MIN_CELL}" and 0 < true < p.MIN_CELL) or shown == str(true))
        return bad

    status = {}
    for r in rows:
        k = norm(r[p.STATUS]) or "(blank)"
        status[k] = status.get(k, 0) + 1
    bad = compare("02_status.csv", p.STATUS, status)
    check("accuracy", f"{mode}: status counts match recount", bad == 0, f"{bad} mismatches")

    years = {}
    for r in rows:
        v = norm(r[p.START])
        if v and re.fullmatch(p.DATE_RE.strip("^$"), v):
            years[v[:4]] = years.get(v[:4], 0) + 1
    bad = compare("05_start_year.csv", f"{p.START}_year", years)
    check("accuracy", f"{mode}: start-year counts match recount", bad == 0, f"{bad} mismatches")

    groups = {}
    for r in rows:
        e = norm(r[p.ENROL])
        try:
            e = float(e.replace(",", "")) if e else None
        except ValueError:
            e = None
        if e is not None:
            g = (norm(r[p.PHASE]) or "(blank)").replace("|", " / ")
            groups.setdefault(g, []).append(e)
    t = pd.read_csv(tdir / "06_enrolment_by_phase.csv", dtype=str, keep_default_na=False)
    bad = 0
    for _, r in t.iterrows():
        vals = groups.get(r[p.PHASE], [])
        if len(vals) < p.MIN_CELL:
            continue
        q1, _, q3 = statistics.quantiles(vals, n=4, method="inclusive")
        bad += any(abs(float(r[k]) - x) > 1e-6 for k, x in
                   [("median", statistics.median(vals)), ("q1", q1), ("q3", q3)])
    check("accuracy", f"{mode}: enrolment median/IQR match recount", bad == 0, f"{bad} mismatches")

    small = 0
    for f in tdir.glob("*.csv"):
        t = pd.read_csv(f, dtype=str, keep_default_na=False)
        for c in ["studies", "studies_with_enrolment"]:
            if c in t:
                small += t[c].isin([str(i) for i in range(1, p.MIN_CELL)]).sum()
    check("accuracy", f"{mode}: no counts of 1-{p.MIN_CELL - 1} visible", small == 0, f"{small} cells")

# ---------- REPRODUCIBILITY ----------
before = folder_hash("outputs_pipeline_synthetic/tables")
run = subprocess.run([sys.executable, "pipeline.py", "--mode", "synthetic"], capture_output=True, text=True)
check("reproducible", "pipeline re-run gives identical tables",
      run.returncode == 0 and folder_hash("outputs_pipeline_synthetic/tables") == before)
syn_hash = sha256(p.SYN_DATA)
run = subprocess.run([sys.executable, "refine_synthetic.py"], capture_output=True, text=True)
check("reproducible", "synthetic data re-made identically (seed 42)", run.returncode == 0 and sha256(p.SYN_DATA) == syn_hash)
check("reproducible", "run_info.txt recorded for both runs",
      all(Path(f"outputs_pipeline_{m}/run_info.txt").exists() for m in ["synthetic", "real"]))
results.append(f"INFO   | reproducible    | python {sys.version.split()[0]}, pandas {pd.__version__}")

# ---------- REPORT ----------
report = "\n".join(results)
counts = {s: sum(line.startswith(s) for line in results) for s in ["PASS", "REVIEW", "FAIL"]}
summary = f"QA SUMMARY: {counts['PASS']} PASS, {counts['REVIEW']} REVIEW, {counts['FAIL']} FAIL"
Path("QA_REPORT.txt").write_text(report + "\n\n" + summary + "\n", encoding="utf-8")
print(report)
print("-" * 70)
print(summary)
print("Saved: QA_REPORT.txt (names, counts and PASS/REVIEW/FAIL only)")
