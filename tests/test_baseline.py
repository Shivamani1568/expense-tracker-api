from datetime import date

from receipts.baseline import regex_extract

RECEIPT = """TAN WOON YANN
BOOK TA .K(TAMAN DAYA) SDN BHD
DATE: 25/12/2018 8:13:39 PM
SUB TOTAL
8.50
TOTAL:
9.00
CASH 10.00"""


def test_regex_baseline_reads_simple_receipt():
    fields = regex_extract(RECEIPT)
    assert fields.merchant == "BOOK TA .K(TAMAN DAYA) SDN BHD"
    assert fields.date == date(2018, 12, 25)
    assert fields.total == 9.00


def test_regex_baseline_handles_empty_text():
    fields = regex_extract("")
    assert fields.merchant is None and fields.date is None and fields.total is None
