"""Score an extractor on the downloaded receipts.
Usage:
  python scripts/evaluate.py --extractor regex  --limit 50
  python scripts/evaluate.py --extractor gemini --limit 10
"""
import argparse
import csv
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # find 'receipts'

from receipts.baseline import regex_extract
from receipts.dataset import load_sroie
from receipts.scoring import FIELDS, accuracy, score_receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--extractor", choices=["regex", "model", "gemini"], default="regex")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--text", choices=["dataset", "ocr"], default="dataset",
                        help="dataset = the dataset's clean OCR text; "
                             "ocr = read the IMAGE ourselves with local OCR (real-world case)")
    parser.add_argument("--delay", type=float, default=6.0,
                        help="seconds to wait between Gemini calls (free-tier rate limit)")
    args = parser.parse_args()

    receipts = load_sroie(limit=args.limit)
    if not receipts:
        sys.exit("No receipts found. Run: python scripts/download_sroie.py")

    if args.extractor == "gemini":
        from receipts.gemini_extractor import GeminiExtractor
        gemini = GeminiExtractor()
        name = f"gemini ({gemini.model})"
    elif args.extractor == "model":
        from receipts.total_model import TotalPicker
        picker = TotalPicker.load("models/total_picker.joblib")
        name = "own model (regex merchant/date + trained total-picker)"
    else:
        name = "regex baseline"
    if args.extractor != "gemini":
        name += f"   [text: {args.text}]"

    rows, results, latencies, errors = [], [], [], 0
    answered = []          # results only for receipts where the API gave an answer
    quota_errors_in_a_row = 0
    for n, r in enumerate(receipts, start=1):
        if args.extractor == "gemini":
            predicted, info = gemini.extract(r.image_path, receipt_id=r.receipt_id)
            if not info["cached"] and n < len(receipts):
                time.sleep(args.delay)
        else:
            start = time.perf_counter()
            if args.text == "ocr":
                from receipts.ocr import ocr_image_cached
                text = ocr_image_cached(r.image_path)
            else:
                text = r.ocr_text
            predicted = regex_extract(text)
            if args.extractor == "model":
                predicted.total = picker.predict_total(text)
            info = {"seconds": time.perf_counter() - start, "error": None, "cached": False}

        if info["error"]:
            errors += 1
            print(f"  {r.receipt_id}: {info['error']}")
            quota_errors_in_a_row = quota_errors_in_a_row + 1 if info.get("code") == 429 else 0
        else:
            quota_errors_in_a_row = 0
        if not info["cached"] and not info["error"]:
            latencies.append(info["seconds"])

        result = score_receipt(predicted, r.truth)
        results.append(result)
        if not info["error"]:
            answered.append(result)
        rows.append({
            "id": r.receipt_id,
            **{f"{f}_ok": result[f] for f in FIELDS},
            **{f"{f}_pred": getattr(predicted, f) for f in FIELDS},
            **{f"{f}_true": getattr(r.truth, f) for f in FIELDS},
            "error": info["error"] or "",
        })
        print(f"{n}/{len(receipts)} done", end="\r")
        if quota_errors_in_a_row >= 3:
            print("\nStopping: 3 rate-limit errors in a row even after retries.")
            print("Your free quota is probably used up for now. Answers so far are cached;")
            print("rerun the same command later and it will continue where it stopped.")
            break

    suffix = "_ocr" if args.text == "ocr" and args.extractor != "gemini" else ""
    out = Path(f"results/{args.extractor}{suffix}.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nExtractor: {name}   Receipts: {len(results)} of {len(receipts)}")
    print("  (correct out of ALL receipts | correct out of receipts it answered)")
    all_acc, ans_acc = accuracy(results), accuracy(answered)
    for field in FIELDS:
        print(f"  {field:<9} {all_acc[field]:5.1f}% | {ans_acc[field]:5.1f}% of {len(answered)}")
    print(f"  errors    {errors} (API failures or invalid JSON)")
    if latencies:
        print(f"  latency   median {statistics.median(latencies) * 1000:.1f} ms "
              f"(over {len(latencies)} fresh calls)")
    print(f"Per-receipt details: {out}")


if __name__ == "__main__":
    main()
