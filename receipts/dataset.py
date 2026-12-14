"""Load the SROIE receipts: image path, OCR text and the correct answer."""
import json
from dataclasses import dataclass
from pathlib import Path

from receipts.parsing import parse_amount, parse_date
from receipts.schema import ReceiptFields


@dataclass
class Receipt:
    receipt_id: str
    image_path: Path
    ocr_text: str
    truth: ReceiptFields


def read_ocr_text(box_file):
    lines = []
    for line in box_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.split(",", 8)
        if len(parts) == 9:
            lines.append(parts[8].strip())
    return "\n".join(lines)


def load_sroie(folder="data/sroie", limit=None):
    folder = Path(folder)
    receipts = []
    for key_file in sorted((folder / "key").glob("*.json"))[:limit]:
        receipt_id = key_file.stem
        key = json.loads(key_file.read_text(encoding="utf-8"))
        truth = ReceiptFields(
            merchant=key.get("company"),
            date=parse_date(key.get("date", "")),
            total=parse_amount(key.get("total", "")),
        )
        if truth.date is None or truth.total is None:
            print(f"skipping {receipt_id}: could not read its correct answer")
            continue
        receipts.append(Receipt(
            receipt_id=receipt_id,
            image_path=folder / "img" / f"{receipt_id}.jpg",
            ocr_text=read_ocr_text(folder / "box" / f"{receipt_id}.csv"),
            truth=truth,
        ))
    return receipts
