"""Turn messy receipt text (dates, money) into clean Python values."""
import datetime
import re

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun",
     "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def parse_amount(text):
    match = re.search(r"\d[\d,]*\.\d{2}", text)
    if not match:
        return None
    return float(match.group().replace(",", ""))


def parse_date(text):
    text = text.lower()
    patterns = [
        (r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", "ymd"),
        (r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2,4})", "dmy"),
        (r"(\d{1,2})[-/ ]([a-z]{3})[a-z]*[-/ ,]+(\d{2,4})", "d_mon_y"),
    ]
    for pattern, order in patterns:
        match = re.search(pattern, text)
        if not match:
            continue
        a, b, c = match.groups()
        try:
            if order == "ymd":
                year, month, day = int(a), int(b), int(c)
            elif order == "dmy":
                day, month, year = int(a), int(b), int(c)
            else:
                day, month, year = int(a), MONTHS.get(b[:3], 0), int(c)
            if year < 100:
                year += 2000
            return datetime.date(year, month, day)
        except ValueError:
            continue
    return None
