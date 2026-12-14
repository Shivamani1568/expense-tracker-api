"""Train the total-picker on tiny made-up receipts (no download needed)."""
from datetime import date

from receipts.dataset import Receipt
from receipts.schema import ReceiptFields
from receipts.total_model import TotalPicker, find_candidates


def make_receipt(total, cash, change, subtotal):
    text = f"SHOP SDN BHD\nITEM A {subtotal:.2f}\nSUB TOTAL {subtotal:.2f}\nGST 0.00\n" \
           f"TOTAL\n{total:.2f}\nCASH\n{cash:.2f}\nCHANGE\n{change:.2f}"
    return Receipt("x", None, text, ReceiptFields(merchant="SHOP", date=date(2026, 1, 1), total=total))


TRAIN = [make_receipt(t, c, round(c - t, 2), t) for t, c in
         [(9.0, 10.0), (23.5, 50.0), (41.2, 100.0), (7.8, 20.0), (64.0, 100.0), (12.3, 15.0)]]


def test_find_candidates_reads_every_amount():
    candidates, lines = find_candidates("TOTAL 9.00\nCASH 10.00\nCHANGE 1.00")
    assert [v for _, v in candidates] == [9.0, 10.0, 1.0]


def test_picker_learns_total_not_cash():
    picker = TotalPicker().fit(TRAIN)
    unseen = make_receipt(30.0, 50.0, 20.0, 30.0)   # cash (50) is the biggest number
    assert picker.predict_total(unseen.ocr_text) == 30.0


def test_no_amounts_returns_none():
    picker = TotalPicker().fit(TRAIN)
    assert picker.predict_total("THANK YOU") is None


def test_save_and_load(tmp_path):
    picker = TotalPicker().fit(TRAIN)
    path = tmp_path / "picker.joblib"
    picker.save(path)
    unseen = make_receipt(30.0, 50.0, 20.0, 30.0)
    assert TotalPicker.load(path).predict_total(unseen.ocr_text) == 30.0
