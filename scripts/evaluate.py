"""Score an extractor on the downloaded receipts. Usage: python scripts/evaluate.py --limit 50"""
import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from receipts.baseline import regex_extract
from receipts.dataset import load_sroie
from receipts.scoring import FIELDS, accuracy, score_receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--out", default="results/regex_baseline.csv")
    args = parser.parse_args()

    receipts = load_sroie(limit=args.limit)
    if not receipts:
        sys.exit("No receipts found. Run: python scripts/download_sroie.py")

    rows, results = [], []
    start = time.perf_counter()
    for r in receipts:
        predicted = regex_extract(r.ocr_text)
        result = score_receipt(predicted, r.truth)
        results.append(result)
        rows.append({
            "id": r.receipt_id,
            **{f"{f}_ok": result[f] for f in FIELDS},
            **{f"{f}_pred": getattr(predicted, f) for f in FIELDS},
            **{f"{f}_true": getattr(r.truth, f) for f in FIELDS},
        })
    seconds = time.perf_counter() - start

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"Extractor: regex baseline   Receipts: {len(receipts)}")
    for field, pct in accuracy(results).items():
        print(f"  {field:<9} {pct:5.1f}% correct")
    print(f"  time      {1000 * seconds / len(receipts):.2f} ms per receipt")
    print(f"Per-receipt details: {args.out}")


if __name__ == "__main__":
    main()
