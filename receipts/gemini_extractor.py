"""Extractor #2: send the receipt IMAGE to Gemini and get back JSON.

Needs GEMINI_API_KEY in a .env file (never commit it).
"""
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from pydantic import ValidationError

from receipts.schema import ReceiptFields

PROMPT = """You are reading a shop receipt. Return JSON with:
- merchant: the shop or company name exactly as printed near the top.
- date: the purchase date as YYYY-MM-DD. On these receipts the day comes before the month.
- total: the final amount the customer paid, as a number. Use the rounded or
  grand total, NOT the subtotal, tax, cash tendered or change.
Use null for anything you cannot read. Do not guess."""


class GeminiExtractor:
    RETRY_CODES = (429, 500, 503)    # rate limit, server error, overloaded

    def __init__(self, model=None, client=None, cache_dir="results/gemini_cache",
                 max_retries=3, retry_wait=10.0, sleep=time.sleep):
        load_dotenv()                                   # reads .env into os.environ
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
        if client is None:
            from google import genai
            from google.genai import types
            client = genai.Client(
                api_key=os.environ["GEMINI_API_KEY"],
                # Give up on any single request after 60 s instead of hanging forever.
                http_options=types.HttpOptions(timeout=60_000),   # milliseconds
            )
        self.client = client
        self.cache_dir = Path(cache_dir)
        self.max_retries = max_retries
        self.retry_wait = retry_wait      # seconds; doubles after each retry
        self.sleep = sleep                # tests pass a fake sleep so they run instantly

    def _call_with_retries(self, image_path):
        """Retry temporary failures (429/500/503), waiting 10s, 20s, 40s..."""
        for attempt in range(self.max_retries + 1):
            try:
                return self._call_api(image_path)
            except Exception as e:
                code = getattr(e, "code", None)
                timed_out = "Timeout" in type(e).__name__
                if (code not in self.RETRY_CODES and not timed_out) or attempt == self.max_retries:
                    raise
                wait = self.retry_wait * 2 ** attempt
                print(f"    {code or 'timeout'} from Gemini, retrying in {wait:.0f}s...")
                self.sleep(wait)

    def _call_api(self, image_path):
        from google.genai import types
        image = types.Part.from_bytes(
            data=Path(image_path).read_bytes(), mime_type="image/jpeg")
        response = self.client.models.generate_content(
            model=self.model,
            contents=[image, PROMPT],
            config=types.GenerateContentConfig(
                temperature=0,                                    # same input -> same output
                response_mime_type="application/json",            # force JSON
                response_json_schema=ReceiptFields.model_json_schema(),  # force OUR shape
            ),
        )
        return response.text

    def extract(self, image_path, receipt_id=None):
        """Return (fields, info). info has latency, error and whether it was cached."""
        cache_file = self.cache_dir / self.model / f"{receipt_id}.json" if receipt_id else None
        info = {"cached": False, "seconds": 0.0, "error": None, "code": None}

        if cache_file and cache_file.exists():          # don't spend free quota twice
            raw = cache_file.read_text()
            info["cached"] = True
        else:
            start = time.perf_counter()
            try:
                raw = self._call_with_retries(image_path)
            except Exception as e:                      # network, quota, bad key...
                info["error"] = f"api: {type(e).__name__}: {e}"[:300]
                info["code"] = getattr(e, "code", None)
                return ReceiptFields(), info
            info["seconds"] = time.perf_counter() - start
            if cache_file:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(raw)

        try:
            return ReceiptFields.model_validate_json(raw), info   # Pydantic checks types
        except ValidationError as e:
            info["error"] = f"invalid_json: {e.errors()[0]['msg']}"
            return ReceiptFields(), info
