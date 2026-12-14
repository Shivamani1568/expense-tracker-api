"""Compare what an extractor predicted with the correct answer."""
import re
from difflib import SequenceMatcher

from receipts.schema import ReceiptFields

FIELDS = ["merchant", "date", "total"]


def normalize_merchant(name):
    name = name.lower()
    name = re.sub(r"[^a-z0-9 ]", " ", name)
    return " ".join(name.split())


def merchant_matches(predicted, expected, threshold=0.8):
    a, b = normalize_merchant(predicted), normalize_merchant(expected)
    return SequenceMatcher(None, a, b).ratio() >= threshold


def score_receipt(predicted: ReceiptFields, expected: ReceiptFields) -> dict:
    result = {}
    for field in FIELDS:
        p = getattr(predicted, field)
        e = getattr(expected, field)
        if p is None or e is None:
            result[field] = p == e
        elif field == "merchant":
            result[field] = merchant_matches(p, e)
        elif field == "total":
            result[field] = abs(p - e) < 0.01
        else:
            result[field] = p == e
    return result


def accuracy(results: list[dict]) -> dict:
    if not results:
        return {field: 0.0 for field in FIELDS}
    return {
        field: round(100 * sum(r[field] for r in results) / len(results), 1)
        for field in FIELDS
    }
