from datetime import date

from receipts.schema import ReceiptFields
from receipts.scoring import accuracy, normalize_merchant, score_receipt

TRUTH = ReceiptFields(merchant="Starbucks Coffee", date=date(2026, 3, 21), total=245.50)


def test_perfect_prediction_scores_all_fields():
    assert score_receipt(TRUTH, TRUTH) == {"merchant": True, "date": True, "total": True}


def test_merchant_ignores_case_and_punctuation():
    assert normalize_merchant("  STARBUCKS Coffee, Ltd. ") == "starbucks coffee ltd"
    pred = TRUTH.model_copy(update={"merchant": "STARBUCKS COFFEE."})
    assert score_receipt(pred, TRUTH)["merchant"] is True


def test_merchant_allows_small_ocr_typos():
    pred = TRUTH.model_copy(update={"merchant": "Starbuks Coffee"})
    assert score_receipt(pred, TRUTH)["merchant"] is True


def test_wrong_merchant_fails():
    pred = TRUTH.model_copy(update={"merchant": "Cafe Coffee Day"})
    assert score_receipt(pred, TRUTH)["merchant"] is False


def test_total_tolerates_rounding_but_not_wrong_amounts():
    close = TRUTH.model_copy(update={"total": 245.501})
    wrong = TRUTH.model_copy(update={"total": 254.50})
    assert score_receipt(close, TRUTH)["total"] is True
    assert score_receipt(wrong, TRUTH)["total"] is False


def test_missing_prediction_counts_as_wrong():
    pred = ReceiptFields()
    assert score_receipt(pred, TRUTH) == {"merchant": False, "date": False, "total": False}


def test_accuracy_is_percent_per_field():
    results = [
        {"merchant": True, "date": True, "total": True},
        {"merchant": False, "date": True, "total": False},
    ]
    assert accuracy(results) == {"merchant": 50.0, "date": 100.0, "total": 50.0}


def test_date_string_is_parsed():
    pred = ReceiptFields(merchant="Starbucks Coffee", date="2026-03-21", total=245.5)
    assert score_receipt(pred, TRUTH)["date"] is True
