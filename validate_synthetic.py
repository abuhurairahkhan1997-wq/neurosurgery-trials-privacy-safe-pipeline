"""Step 5: is the synthetic data fit for building the pipeline?
Compares real and synthetic data column by column (aliases only) and prints
bands and PASS/WARN, never real values or exact real statistics."""
import json, math, re, sys, warnings
from pathlib import Path
import pandas as pd

warnings.filterwarnings("ignore")
REAL = Path("data/raw/YOUR_REAL_FILE.csv")
SYN = Path(sys.argv[1] if len(sys.argv) > 1 else "synthetic_data/synthetic_dataset.csv")
MAP = Path("profiler_output/PRIVATE_column_mapping.json")
MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "?"}

mapping = json.loads(MAP.read_text(encoding="utf-8"))["columns"]
real = pd.read_csv(REAL, dtype=str, keep_default_na=False)
syn = pd.read_csv(SYN, dtype=str, keep_default_na=False)
real = real.rename(columns={v["name"]: k for k, v in mapping.items()})

def present(s):
    return s[~s.str.strip().str.lower().isin(MISSING)]

def pct(x):
    return 100 * x

def profile(s):
    p = present(s)
    n = max(len(p), 1)
    num = pd.to_numeric(p.str.replace(",", ""), errors="coerce")
    date = pd.to_datetime(p, errors="coerce", format="mixed") if len(p) else pd.Series(dtype="datetime64[ns]")
    date_like = p.str.fullmatch(r"\d{4}-\d{2}(-\d{2})?").mean() if len(p) else 0
    med = num.median()
    return {"missing": pct(1 - len(p) / max(len(s), 1)), "numeric": pct(num.notna().mean()) if len(p) else 0,
            "date": pct(max(date.notna().mean() if len(p) else 0, date_like)), "multi": pct(p.str.contains("|", regex=False).mean()) if len(p) else 0,
            "mag": None if pd.isna(med) or med <= 0 else math.floor(math.log10(med)), "distinct": pct(p.nunique() / n)}

print(f"{'column':12s} {'check':40s} result")
issues = 0
for col in syn.columns:
    r, s = profile(real[col]), profile(syn[col])
    notes = []
    if abs(r["missing"] - s["missing"]) > 10: notes.append("missing share differs by >10 points")
    if abs(r["numeric"] - s["numeric"]) > 20: notes.append("numeric share differs by >20 points")
    if r["date"] > 80 and s["date"] < 50: notes.append("real is date-like, synthetic is not")
    if r["multi"] > 5 and s["multi"] < 1: notes.append("real has '|' multi-values, synthetic has none")
    if r["mag"] is not None and s["mag"] is not None and abs(r["mag"] - s["mag"]) >= 1:
        notes.append(f"typical size differs by ~{abs(r['mag'] - s['mag'])} order(s) of 10")
    if not notes: print(f"{col:12s} {'structure':40s} PASS")
    for n_ in notes:
        issues += 1
        print(f"{col:12s} {n_:40s} WARN")

# Privacy: no real record or real text value may appear in the synthetic data.
real_rows = set(map(tuple, real[syn.columns].values))
row_copies = sum(1 for row in map(tuple, syn.values) if row in real_rows)
# Calendar dates are ignored: random dates in the same years will match some real ones by chance.
DATE = re.compile(r"\d{4}-\d{2}(-\d{2})?")
real_vals = {v.strip().lower() for c in syn.columns for v in real[c] if len(v.strip()) >= 8 and not DATE.fullmatch(v.strip())}
syn_vals = {v.strip().lower() for c in syn.columns for v in syn[c] if len(v.strip()) >= 8 and not DATE.fullmatch(v.strip())}
value_copies = len(real_vals & syn_vals)
print("-" * 60)
print(f"Real rows copied into synthetic : {row_copies}  -> {'PASS' if row_copies == 0 else 'FAIL'}")
print(f"Real text values (8+ chars) reused: {value_copies}  -> {'PASS' if value_copies == 0 else 'CHECK'}")
print(f"Structure warnings: {issues}  -> {'PASS' if issues == 0 else 'fix before building the pipeline'}")
