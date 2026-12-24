"""Step 8 drill: cause one harmless error on purpose, to practise safe debugging.
It only reads the data; nothing is changed or saved except the error reports."""
import argparse
from pathlib import Path

import pipeline as p
from safe_errors import safe_run


def drill(mode, data_path):
    df = p.load(mode, data_path)
    first_value = df[p.STATUS].iloc[0]
    return int(first_value)  # deliberate mistake: a text category cannot become a number


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["synthetic", "real"], default="synthetic")
    parser.add_argument("--data", help="override the input file path")
    args = parser.parse_args()
    data_path = Path(args.data) if args.data else (p.REAL_DATA if args.mode == "real" else p.SYN_DATA)
    safe_run(lambda: drill(args.mode, data_path), mode=args.mode,
             log_dir=Path(f"outputs_pipeline_{args.mode}"))
