"""Photo in, DRAFT expense out. Runs fully on this computer.

photo --(local OCR)--> text --(regex: merchant, date)--------> draft
                            --(own model: total)-------------/
                            --(keyword rules: category)-----/
Nothing is saved here: the user checks the draft and saves it themselves.
"""
from pathlib import Path

from receipts.baseline import regex_extract

DEFAULT_MODEL = Path(__file__).resolve().parent.parent / "models" / "total_picker.joblib"

CATEGORY_KEYWORDS = {
    "Food": ("RESTAURANT", "CAFE", "COFFEE", "BAKERY", "FOOD", "KITCHEN", "NASI",
             "BIRYANI", "PIZZA", "BURGER", "TEA", "MAMAK", "SWIGGY", "ZOMATO"),
    "Transport": ("PETROL", "PETRONAS", "SHELL", "FUEL", "PARKING", "TAXI", "UBER",
                  "OLA", "METRO"),
    "Utilities": ("TSSPDCL", "TSNPDCL", "APSPDCL", "BESCOM", "TANGEDCO", "MSEDCL",
                  "ELECTRICITY", "POWER DISTRIBUTION", "WATER BOARD", "BROADBAND",
                  "RECHARGE", "AIRTEL", "JIO", "GAS BILL", "TNB", "SYABAS"),
    "Health": ("PHARMACY", "FARMASI", "CLINIC", "HOSPITAL", "MEDICAL", "APOLLO"),
    "Education": ("BOOK", "STATIONERY", "STATIONARY", "SCHOOL", "COLLEGE"),
    "Shopping": ("MART", "SUPERMARKET", "HARDWARE", "D.I.Y", "TRADING", "STORE",
                 "ENTERPRISE", "GIFT", "DECO"),
}


def suggest_category(text):
    """Very simple first version: the first category whose keyword appears."""
    upper = text.upper()
    for category, words in CATEGORY_KEYWORDS.items():
        if any(word in upper for word in words):
            return category
    return "Other"


class ReceiptReader:
    def __init__(self, ocr=None, picker=None, model_path=DEFAULT_MODEL):
        self._ocr = ocr                  # tests pass a fake OCR function
        self._picker = picker
        self._model_path = model_path

    def ocr(self, image_path):
        if self._ocr is None:
            from receipts.ocr import ocr_image
            self._ocr = ocr_image
        return self._ocr(image_path)

    def picker(self):
        if self._picker is None:
            from receipts.total_model import TotalPicker
            self._picker = TotalPicker.load(self._model_path)
        return self._picker

    def extract(self, image_path) -> dict:
        text = self.ocr(image_path)
        fields = regex_extract(text)
        fields.total = self.picker().predict_total(text)
        draft = {
            "amount": fields.total,
            "date": fields.date.isoformat() if fields.date else None,
            "description": fields.merchant or "",
            "category": suggest_category(text),
        }
        draft["needs_review"] = [k for k in ("amount", "date", "description") if not draft[k]]
        return draft
