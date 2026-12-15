"""Train the total-picker on SROIE receipts 050-625.
Receipts 000-049 are NEVER used here: they are our test set.
Usage:
  python scripts/download_sroie.py --count 626 --no-images
  python scripts/train_total_model.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from receipts.dataset import load_sroie
from receipts.total_model import TotalPicker

MODEL_PATH = "models/total_picker.joblib"
TEST_IDS = {f"{i:03d}" for i in range(50)}


def main():
    train = [r for r in load_sroie() if r.receipt_id not in TEST_IDS]
    if len(train) < 100:
        sys.exit("Not enough training receipts. Run: "
                 "python scripts/download_sroie.py --count 626 --no-images")
    picker = TotalPicker().fit(train)
    correct = sum(abs((picker.predict_total(r.ocr_text) or -1) - r.truth.total) < 0.01
                  for r in train)
    print(f"Trained on {len(train)} receipts")
    print(f"Accuracy on its own training receipts: {100 * correct / len(train):.1f}% "
          "(this is optimistic; the real score is on the test set via evaluate.py)")
    picker.save(MODEL_PATH)
    print(f"Saved {MODEL_PATH}")


if __name__ == "__main__":
    main()
