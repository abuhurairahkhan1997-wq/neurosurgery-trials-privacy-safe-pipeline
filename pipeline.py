"""Step 6: descriptive analysis pipeline (clinical trial registry records).

Built and tested on SYNTHETIC data only, then run on the real data locally.
Uses column aliases (column_001 ...), so no real column names appear here.
Free-text columns (titles, links) are never analysed or written out.
Counts below MIN_CELL are shown as "<5" in every table and left out of figures.

Usage:
    python pipeline.py --mode synthetic
    python pipeline.py --mode real
"""
import argparse
import hashlib
import json
import platform
import re
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from safe_errors import register_real_data, safe_run

REAL_DATA = Path("data/raw/YOUR_REAL_FILE.csv")
SYN_DATA = Path("synthetic_data/synthetic_dataset.csv")
MAPPING = Path("profiler_output/PRIVATE_column_mapping.json")
MIN_CELL = 5
TOP_N = 15
MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "?"}
DATE_RE = r"^\d{4}-\d{2}(-\d{2})?$"

# Role of each alias. For confidential data, keep this block in a private file.
ID, START, STATUS, STUDY_TYPE, PHASE = "column_001", "column_003", "column_004", "column_005", "column_006"
ENROL, ENROL_TYPE, SPONSOR = "column_007", "column_008", "column_009"
CONDITIONS, INTERVENTIONS, COUNTRIES, N_COUNTRIES = "column_010", "column_011", "column_012", "column_013"
FREE_TEXT = ["column_002", "column_014"]  # titles and links: never analysed
USED = [ID, START, STATUS, STUDY_TYPE, PHASE, ENROL, ENROL_TYPE, SPONSOR,
        CONDITIONS, INTERVENTIONS, COUNTRIES, N_COUNTRIES]


# ---------- 1. Load ----------
def load(mode, path):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if mode == "real":
        mapping = json.loads(MAPPING.read_text(encoding="utf-8"))["columns"]
        df = df.rename(columns={v["name"]: k for k, v in mapping.items()})
        register_real_data(df)
    missing_cols = [c for c in USED if c not in df.columns]
    if missing_cols:
        raise KeyError(f"Expected aliases not found: {missing_cols}")
    return df[USED].copy()


# ---------- 2. Clean ----------
def clean(df):
    df = df.apply(lambda s: s.str.strip())
    is_missing = df.apply(lambda s: s.str.lower().isin(MISSING))
    df = df.mask(is_missing)
    dated = df[START].str.match(DATE_RE, na=False)
    df["start_year"] = pd.to_numeric(df[START].where(dated).str[:4], errors="coerce")
    df["enrol_n"] = pd.to_numeric(df[ENROL].str.replace(",", ""), errors="coerce")
    df["n_countries"] = pd.to_numeric(df[N_COUNTRIES], errors="coerce")
    df[PHASE] = df[PHASE].str.replace("|", " / ", regex=False)  # a combined phase is one category
    quality = {
        "rows": len(df),
        f"duplicate {ID} values": int(df[ID].dropna().duplicated().sum()),
        f"{START} values not in YYYY-MM(-DD) form": int((df[START].notna() & ~dated).sum()),
        f"{ENROL} values that are not numbers": int((df[ENROL].notna() & df["enrol_n"].isna()).sum()),
        f"negative {ENROL} values": int((df["enrol_n"] < 0).sum()),
    }
    for c in USED:
        quality[f"missing {c} (%)"] = round(100 * float(is_missing[c].mean()), 1)
    return df, quality


# ---------- 3. Summarise ----------
def small(n):
    return f"<{MIN_CELL}" if 0 < n < MIN_CELL else n


def count_table(series, label, total=None, top=None):
    counts = series.fillna("(blank)").value_counts()
    if top:
        counts = counts.head(top)
    total = total or len(series)
    out = pd.DataFrame({label: counts.index, "studies": counts.values})
    out["percent"] = (100 * out["studies"] / total).round(1)
    hidden = out["studies"] < MIN_CELL
    out.loc[hidden, "percent"] = np.nan
    out["studies"] = out["studies"].map(small)
    return out


def multi_value_table(series, label, total):
    parts = series.dropna().str.split("|").explode().str.strip()
    parts = parts[parts != ""]
    # Count each study once per value, even if a value is repeated in one cell.
    pairs = pd.DataFrame({"study": parts.index, "value": parts.values}).drop_duplicates()
    return count_table(pairs["value"], label, total=total, top=TOP_N)


def enrolment_table(df, by):
    rows = []
    for group, s in df.groupby(df[by].fillna("(blank)"))["enrol_n"]:
        s = s.dropna()
        if len(s) < MIN_CELL:
            rows.append({by: group, "studies_with_enrolment": small(len(s))})
            continue
        rows.append({by: group, "studies_with_enrolment": len(s),
                     "median": s.median(), "q1": s.quantile(0.25), "q3": s.quantile(0.75)})
    return pd.DataFrame(rows)


def country_count_table(n):
    bins = pd.cut(n, [0, 1, 5, np.inf], labels=["1", "2-5", "6+"])
    return count_table(bins.astype("object"), f"{N_COUNTRIES}_band")


def summarise(df, quality):
    total = len(df)
    q = pd.DataFrame({"check": list(quality), "value": pd.Series(list(quality.values()), dtype=object)})
    is_count = ~q["check"].str.endswith("(%)") & (q["check"] != "rows")
    q.loc[is_count, "value"] = q.loc[is_count, "value"].map(small)
    years = df["start_year"].dropna().astype(int)
    year_table = count_table(years, f"{START}_year").sort_values(f"{START}_year")
    return {
        "01_data_quality": q,
        "02_status": count_table(df[STATUS], STATUS),
        "03_study_type": count_table(df[STUDY_TYPE], STUDY_TYPE),
        "04_phase": count_table(df[PHASE], PHASE),
        "05_start_year": year_table,
        "06_enrolment_by_phase": enrolment_table(df, PHASE),
        "07_enrolment_by_type": enrolment_table(df, ENROL_TYPE),
        "08_sponsor_class": count_table(df[SPONSOR], SPONSOR),
        "09_top_conditions": multi_value_table(df[CONDITIONS], f"{CONDITIONS}_value", total),
        "10_intervention_types": multi_value_table(df[INTERVENTIONS], f"{INTERVENTIONS}_value", total),
        "11_top_countries": multi_value_table(df[COUNTRIES], f"{COUNTRIES}_value", total),
        "12_countries_per_study": country_count_table(df["n_countries"]),
    }


# ---------- 4. Figures ----------
def style():
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.titlelocation": "left",
                         "axes.spines.top": False, "axes.spines.right": False,
                         "savefig.dpi": 300, "savefig.bbox": "tight"})


def bar_figure(table, label, path, title, horizontal=False):
    shown = table[table["studies"].map(lambda v: isinstance(v, (int, np.integer)))]
    fig, ax = plt.subplots(figsize=(7.2, 4))
    if horizontal:
        shown = shown.iloc[::-1]
        ax.barh(shown[label].astype(str), shown["studies"].astype(int), color="#2C5F8A")
        ax.set_xlabel("Number of studies")
    else:
        ax.bar(shown[label].astype(str), shown["studies"].astype(int), color="#2C5F8A")
        ax.set_ylabel("Number of studies")
        ax.tick_params(axis="x", labelrotation=90)
    ax.set_title(title)
    note = f"Groups with fewer than {MIN_CELL} studies are not shown." if len(shown) < len(table) else ""
    if note:
        fig.text(0, -0.02, note, fontsize=8, color="#555555")
    fig.savefig(path)
    plt.close(fig)


def enrolment_figure(df, path):
    groups = df.dropna(subset=["enrol_n"]).groupby(df[PHASE].fillna("(blank)"))["enrol_n"]
    data = [(g, s.values) for g, s in groups if len(s) >= MIN_CELL]
    data = sorted(data, key=lambda x: -len(x[1]))[:8]
    fig, ax = plt.subplots(figsize=(7.2, 4))
    ax.boxplot([d for _, d in data], showfliers=False)
    ax.set_xticks(range(1, len(data) + 1))
    ax.set_xticklabels([f"{g}\n(n={len(d)})" for g, d in data], fontsize=8)
    ax.set_yscale("symlog", linthresh=1)
    ax.set_ylim(bottom=0)
    ax.set_ylabel(f"{ENROL} (symlog scale)")
    ax.set_title(f"{ENROL} by {PHASE} (box: median and IQR; whiskers: 1.5 x IQR; outliers not shown)")
    fig.savefig(path)
    plt.close(fig)


# ---------- 5. Run ----------
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(mode, data_path, out):
    (out / "tables").mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    df, quality = clean(load(mode, data_path))
    tables = summarise(df, quality)
    for name, t in tables.items():
        t.to_csv(out / "tables" / f"{name}.csv", index=False)
    style()
    bar_figure(tables["05_start_year"], f"{START}_year", out / "figures" / "fig1_start_year.png",
               f"Studies by year of {START} (n={len(df)} studies)")
    bar_figure(tables["02_status"], STATUS, out / "figures" / "fig2_status.png",
               f"Studies by {STATUS} (n={len(df)} studies)", horizontal=True)
    enrolment_figure(df, out / "figures" / "fig3_enrolment_by_phase.png")
    (out / "run_info.txt").write_text(
        f"mode: {mode}\nrun: {datetime.now():%Y-%m-%d %H:%M}\ninput sha256: {sha256(data_path)}\n"
        f"python {platform.python_version()}, pandas {pd.__version__}, "
        f"numpy {np.__version__}, matplotlib {matplotlib.__version__}\n", encoding="utf-8")

    # Checks: print only names, counts and PASS/FAIL, never data values.
    written = sorted(p.name for p in out.rglob("*") if p.is_file())
    real_names = ([v["name"].lower() for v in json.loads(MAPPING.read_text(encoding="utf-8"))["columns"].values()]
                  if MAPPING.exists() else None)  # the private mapping is absent in the public copy
    # Labels the code wrote (headers, check names); data values are not labels.
    labels = [str(c) for t in tables.values() for c in t.columns] + list(tables["01_data_quality"]["check"])
    text = " ".join(labels).lower()
    leaked = [n for n in (real_names or []) if re.search(rf"(?<![a-z0-9_]){re.escape(n)}(?![a-z0-9_])", text)]
    print(f"PIPELINE FINISHED ({mode} mode)")
    print(f"  tables : {len(tables)}   figures: 3   files written: {len(written)}")
    for name, t in tables.items():
        print(f"  {name:28s} {len(t):3d} rows")
    if real_names is None:
        print("  real column names in labels : skipped (private mapping not present)")
    else:
        print(f"  real column names in labels : {len(leaked)}  -> {'PASS' if not leaked else 'FAIL'}")
    free = len(set(FREE_TEXT) & set(USED))
    print(f"  free-text columns analysed  : {free}  -> {'PASS' if free == 0 else 'FAIL'}")
    print(f"Saved in: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["synthetic", "real"], default="synthetic")
    parser.add_argument("--data", help="override the input file path")
    args = parser.parse_args()
    data_path = Path(args.data) if args.data else (REAL_DATA if args.mode == "real" else SYN_DATA)
    out = Path(f"outputs_pipeline_{args.mode}")
    safe_run(lambda: main(args.mode, data_path, out), mode=args.mode, log_dir=out)
