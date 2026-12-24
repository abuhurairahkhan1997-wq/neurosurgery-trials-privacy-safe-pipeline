"""Step 5b: make the synthetic data more realistic where validation warned.
Learns only COARSE, ROUNDED properties of the real data locally (format shares,
5-year date range, rounded typical size) and applies them to the fictional data.
Prints aliases and bands only. The kit's original output is kept as a backup."""
import json, math, re
from pathlib import Path
import numpy as np
import pandas as pd

REAL = Path("data/raw/YOUR_REAL_FILE.csv")
SYN = Path("synthetic_data/synthetic_dataset.csv")
BACKUP = Path("synthetic_data/synthetic_dataset_kit_original.csv")
META = json.loads(Path("profiler_output/metadata.json").read_text(encoding="utf-8"))
MAP = json.loads(Path("profiler_output/PRIVATE_column_mapping.json").read_text(encoding="utf-8"))["columns"]
MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "?"}
rng = np.random.default_rng(42)

if not BACKUP.exists():
    BACKUP.write_bytes(SYN.read_bytes())
syn = pd.read_csv(BACKUP, dtype=str, keep_default_na=False)
real = pd.read_csv(REAL, dtype=str, keep_default_na=False).rename(columns={v["name"]: k for k, v in MAP.items()})

def present_mask(s):
    return ~s.str.strip().str.lower().isin(MISSING)

def round_to(x, step):
    return step * round(x / step)

changes = []
for col in syn.columns:
    r = real[col][present_mask(real[col])]
    m = present_mask(syn[col])
    if len(r) == 0 or m.sum() == 0:
        continue
    # 1. Partial ISO dates (YYYY-MM or YYYY-MM-DD)
    is_date = r.str.fullmatch(r"\d{4}-\d{2}(-\d{2})?")
    if is_date.mean() > 0.8:
        years = r[is_date].str[:4].astype(int)
        lo = 5 * math.floor(years.quantile(0.05) / 5)
        hi = 5 * math.ceil(years.quantile(0.95) / 5)
        partial = round_to(r[is_date].str.len().eq(7).mean(), 0.1)
        n = int(m.sum())
        y = rng.integers(lo, hi + 1, n); mo = rng.integers(1, 13, n); d = rng.integers(1, 29, n)
        full = [f"{a}-{b:02d}-{c:02d}" for a, b, c in zip(y, mo, d)]
        short = rng.random(n) < partial
        syn.loc[m, col] = [f[:7] if s else f for f, s in zip(full, short)]
        changes.append(f"{col}: partial dates, years {lo}-{hi} (5-year band), YYYY-MM share ~{partial:.0%}")
        continue
    # 2. Multi-value fields joined with '|'
    multi = r.str.contains("|", regex=False)
    if multi.mean() > 0.05:
        share = round_to(multi.mean(), 0.05)
        max_parts = int(min(4, r[multi].str.count(r"\|").max() + 1))
        pool = syn.loc[m, col].unique()
        idx = syn.index[m][rng.random(int(m.sum())) < share]
        for i in idx:
            k = int(rng.integers(2, max_parts + 1))
            syn.at[i, col] = "|".join(rng.choice(pool, size=min(k, len(pool)), replace=False))
        changes.append(f"{col}: ~{share:.0%} of values now hold 2-{max_parts} parts joined by '|'")
        continue
    # 3. Typical size of numbers (median rounded to 1 significant figure)
    rn = pd.to_numeric(r.str.replace(",", ""), errors="coerce").dropna()
    sn = pd.to_numeric(syn.loc[m, col].str.replace(",", ""), errors="coerce")
    if len(rn) > 0.9 * len(r) and sn.notna().mean() > 0.9:
        rmed, smed = rn.median(), sn.median()
        if rmed > 0 and smed > 0 and abs(math.floor(math.log10(rmed)) - math.floor(math.log10(smed))) >= 1:
            target = float(f"{rmed:.0g}")
            scaled = sn * (target / smed)
            if (rn % 1 == 0).all():
                scaled = scaled.round()
            ok = sn.notna()
            syn.loc[sn.index[ok], col] = scaled[ok].map(lambda v: f"{v:.0f}" if (rn % 1 == 0).all() else f"{v}")
            changes.append(f"{col}: typical size scaled to ~{target:g} (1 significant figure)")

# Keep the profiler's rules, e.g. "each column_006 value has one column_005 value"
for t in META["tables"]:
    for rule in t.get("rules", []):
        if rule.get("type") == "one_value_per_group":
            a, b = rule["from"], rule["to"]
            first = syn.groupby(a)[b].agg(lambda s: s.mode().iat[0])
            syn[b] = syn[a].map(first).where(syn[a].ne(""), syn[b])
            held = syn[syn[a].ne("")].groupby(a)[b].nunique().le(1).mean()
            changes.append(f"rule kept: each {a} value has one {b} value ({held:.0%} of groups)")

syn.to_csv(SYN, index=False)
print("SYNTHETIC DATA REFINED (still 100% fictional)")
for c in changes:
    print("  -", c)
print(f"Saved: {SYN}  (kit original kept as {BACKUP.name})")
