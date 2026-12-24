"""Step 3: privacy review of the shareable profiler outputs. Prints counts and PASS/FAIL only."""
import json, re
from pathlib import Path
import pandas as pd

REAL = Path("data/raw/YOUR_REAL_FILE.csv")
OUT = Path("profiler_output")
SHAREABLE = [OUT / "metadata.json", OUT / "synthetic_dataset_prompt.txt"]

real = pd.read_csv(REAL, dtype=str, keep_default_na=False)
mapping = json.loads((OUT / "PRIVATE_column_mapping.json").read_text(encoding="utf-8"))
names = {v["name"].lower() for v in mapping["columns"].values()} | {t.lower() for t in mapping["tables"].values()}
values = set()
for col in real.columns:
    for v in real[col].unique():
        for piece in re.split(r"[|;,]", v):
            piece = piece.strip().lower()
            if len(piece) >= 5 and not piece.replace(".", "").isdigit():
                values.add(piece)
n_rows = len(real)
# Words the kit itself writes into every metadata file (e.g. "unknown", "other") are not leaks.
kit_text = " ".join(Path(f).read_text(encoding="utf-8").lower() for f in ["step1_profiler.py", "kit_common.py", "README.md"])
kit_words = set(re.findall(r"[a-z0-9_]+", kit_text))
generic = {v for v in values if re.fullmatch(r"[a-z0-9_]+", v) and v in kit_words}
values -= generic

def check(path):
    text = path.read_text(encoding="utf-8").lower()
    words = set(re.findall(r"[a-z0-9_]+", text))
    name_hits = sum(1 for n in names if (n in words if re.fullmatch(r"[a-z0-9_]+", n) else n in text))
    value_hits = sum(1 for v in values if (v in words if re.fullmatch(r"[a-z0-9_]+", v) else v in text))
    count_hit = bool(re.search(rf"\b{n_rows}\b|\b{n_rows:,}\b", text))
    return name_hits, value_hits, count_hit

print(f"Real text values checked: {len(values):,} | real names checked: {len(names)} | generic kit words skipped: {len(generic)}")
ok = True
for p in SHAREABLE:
    n, v, c = check(p)
    status = "PASS" if (n == 0 and v == 0 and not c) else "FAIL"
    ok &= status == "PASS"
    print(f"{p.name:32s} real names: {n}  real values: {v}  exact row count: {'yes' if c else 'no'}  -> {status}")
print("OVERALL:", "PASS - safe to review by eye" if ok else "FAIL - do not share; tell Claude which line failed")
