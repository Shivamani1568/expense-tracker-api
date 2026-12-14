"""Extractor #3: our OWN small model that picks the total from OCR text.

Idea: every money amount on the receipt is a candidate. For each candidate we
compute a few simple features (is 'TOTAL' nearby? is it the biggest amount?
is 'CASH' or 'CHANGE' nearby? ...). A logistic-regression classifier learns
from ~570 labelled receipts which candidate is the real total.
"""
import re
from pathlib import Path

import joblib
from sklearn.linear_model import LogisticRegression

AMOUNT = re.compile(r"\d[\d,]*\.\d{2}")
KEYWORDS = {
    "total": ("TOTAL", "AMOUNT DUE", "NETT", "NET AMT", "GRAND"),
    "sub": ("SUB", "SUBTOTAL"),
    "cash": ("CASH", "TENDER", "PAID", "CARD", "VISA", "MASTER"),
    "change": ("CHANGE", "BALANCE"),
    "tax": ("GST", "TAX", "SST", "SERVICE"),
    "round": ("ROUND",),
    "discount": ("DISC", "SAVING"),
}
FEATURE_NAMES = (
    [f"{k}_same_line" for k in KEYWORDS]
    + [f"{k}_prev_lines" for k in KEYWORDS]
    + ["position", "is_max", "value_rank", "times_seen", "is_last_amount"]
)


def find_candidates(ocr_text):
    """Return [(line_index, value)] for every amount, plus the cleaned lines."""
    lines = [l.strip().upper() for l in ocr_text.splitlines() if l.strip()]
    candidates = []
    for i, line in enumerate(lines):
        for match in AMOUNT.findall(line):
            candidates.append((i, float(match.replace(",", ""))))
    return candidates, lines


def candidate_features(candidates, lines):
    """One row of numbers per candidate (the model only sees these numbers)."""
    values = [v for _, v in candidates]
    distinct = sorted(set(values), reverse=True)
    rows = []
    for n, (i, value) in enumerate(candidates):
        same = lines[i]
        prev = " ".join(lines[max(0, i - 2):i])
        row = [int(any(w in same for w in words)) for words in KEYWORDS.values()]
        row += [int(any(w in prev for w in words)) for words in KEYWORDS.values()]
        row += [
            i / max(1, len(lines) - 1),                 # 0 = top, 1 = bottom
            int(value == distinct[0]),                  # biggest amount?
            distinct.index(value) / max(1, len(distinct) - 1),
            min(values.count(value), 5) / 5,            # totals are often repeated
            int(n == len(candidates) - 1),
        ]
        rows.append(row)
    return rows


def build_training_set(receipts):
    """Turn receipts into (X, y): y=1 if that candidate equals the true total."""
    X, y = [], []
    for r in receipts:
        candidates, lines = find_candidates(r.ocr_text)
        if not candidates:
            continue
        for (_, value), row in zip(candidates, candidate_features(candidates, lines)):
            X.append(row)
            y.append(int(abs(value - r.truth.total) < 0.01))
    return X, y


class TotalPicker:
    def __init__(self, model=None):
        self.model = model or LogisticRegression(max_iter=1000, class_weight="balanced")

    def fit(self, receipts):
        X, y = build_training_set(receipts)
        self.model.fit(X, y)
        return self

    def predict_total(self, ocr_text):
        candidates, lines = find_candidates(ocr_text)
        if not candidates:
            return None
        scores = self.model.predict_proba(candidate_features(candidates, lines))[:, 1]
        best = max(range(len(candidates)), key=lambda k: scores[k])
        return candidates[best][1]

    def save(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.model, path)

    @classmethod
    def load(cls, path):
        return cls(joblib.load(path))
