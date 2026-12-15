"""Read text from a receipt photo on your own computer (no API, no quota).

Uses RapidOCR: a free OCR engine whose small models come inside the pip
package and run on the CPU through ONNX Runtime.
"""
import logging
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)          # load the OCR models once, then reuse them
def _engine():
    from rapidocr import RapidOCR
    logging.getLogger("RapidOCR").setLevel(logging.WARNING)   # hide info messages
    return RapidOCR()


def ocr_image(image_path) -> str:
    """Return the text found in the image, one detected text box per line,
    top to bottom (the same layout as the SROIE box files)."""
    result = _engine()(str(image_path))
    return "\n".join(result.txts or [])


def ocr_image_cached(image_path, cache_dir="results/ocr_cache") -> str:
    """OCR takes ~1-2 s per image, so save the text and reuse it next time."""
    cache_file = Path(cache_dir) / (Path(image_path).stem + ".txt")
    if cache_file.exists():
        return cache_file.read_text(encoding="utf-8")
    text = ocr_image(image_path)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(text, encoding="utf-8")
    return text
