from receipts.pipeline import ReceiptReader, suggest_category

TEXT = """MR D.I.Y. (M) SDN BHD
DATE: 12-01-19
TOTAL
33.90
CASH
50.00"""


class FakePicker:
    def predict_total(self, text):
        return 33.9


def test_reader_builds_draft_from_ocr_text():
    reader = ReceiptReader(ocr=lambda path: TEXT, picker=FakePicker())
    draft = reader.extract("any.jpg")
    assert draft == {"amount": 33.9, "date": "2019-01-12",
                     "description": "MR D.I.Y. (M) SDN BHD",
                     "category": "Shopping", "needs_review": []}


def test_missing_fields_are_flagged_for_review():
    class NoTotal:
        def predict_total(self, text):
            return None
    draft = ReceiptReader(ocr=lambda p: "", picker=NoTotal()).extract("x.jpg")
    assert set(draft["needs_review"]) == {"amount", "date", "description"}


def test_suggest_category():
    assert suggest_category("STARBUCKS COFFEE") == "Food"
    assert suggest_category("APOLLO PHARMACY") == "Health"
    assert suggest_category("RANDOM 123") == "Other"


def test_indian_utility_bills_are_utilities():
    assert suggest_category("TSSPDCL ELECTRICITY BILL") == "Utilities"
    assert suggest_category("Airtel Broadband") == "Utilities"
