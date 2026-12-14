"""Extractor #1: plain rules (regex), no AI. Every later model must beat this."""
import re

from receipts.parsing import parse_amount, parse_date
from receipts.schema import ReceiptFields

COMPANY_WORDS = ("SDN BHD", "SDN. BHD", "ENTERPRISE", "TRADING", "PVT LTD", "LTD")


def find_merchant(lines):
    for line in lines[:8]:
        if any(word in line.upper() for word in COMPANY_WORDS):
            return line
    for line in lines:
        if re.search(r"[A-Za-z]{3}", line):
            return line
    return None


def find_date(lines):
    for line in lines:
        found = parse_date(line)
        if found:
            return found
    return None


def find_total(lines):
    best = None
    for i, line in enumerate(lines):
        upper = line.upper()
        if "TOTAL" in upper and "SUB" not in upper:
            for candidate in lines[i:i + 3]:
                amount = parse_amount(candidate)
                if amount is not None:
                    best = amount
                    break
    return best


def regex_extract(ocr_text: str) -> ReceiptFields:
    lines = [line.strip() for line in ocr_text.splitlines() if line.strip()]
    return ReceiptFields(
        merchant=find_merchant(lines),
        date=find_date(lines),
        total=find_total(lines),
    )
