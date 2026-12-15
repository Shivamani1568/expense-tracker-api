"""OCR on a tiny generated image. Skipped if RapidOCR is not installed."""
import pytest

pytest.importorskip("rapidocr")
from PIL import Image, ImageDraw, ImageFont

from receipts.ocr import ocr_image, ocr_image_cached


def make_receipt_image(path):
    image = Image.new("RGB", (480, 200), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=32)
    draw.text((20, 30), "TOTAL 45.90", fill="black", font=font)
    draw.text((20, 110), "CASH 50.00", fill="black", font=font)
    image.save(path)


def test_ocr_reads_printed_text(tmp_path):
    image = tmp_path / "r.png"
    make_receipt_image(image)
    text = ocr_image(image)
    assert "45.90" in text
    assert "50.00" in text


def test_ocr_cache_reuses_saved_text(tmp_path):
    image = tmp_path / "r.png"
    make_receipt_image(image)
    cache = tmp_path / "cache"
    first = ocr_image_cached(image, cache_dir=cache)
    (cache / "r.txt").write_text("FROM CACHE")
    assert ocr_image_cached(image, cache_dir=cache) == "FROM CACHE"
    assert "45.90" in first
