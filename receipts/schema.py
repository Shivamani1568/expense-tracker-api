"""The shape of the data we want to pull out of a receipt."""
import datetime
from typing import Optional

from pydantic import BaseModel


class ReceiptFields(BaseModel):
    merchant: Optional[str] = None            # shop name
    date: Optional[datetime.date] = None      # purchase date
    total: Optional[float] = None             # final amount paid
