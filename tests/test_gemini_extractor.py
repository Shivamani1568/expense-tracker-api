"""Test the Gemini extractor WITHOUT calling Google: we pass in a fake client.
This keeps CI free, fast and independent of the network."""
from datetime import date

from receipts.gemini_extractor import GeminiExtractor


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, 0

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return FakeResponse(self.reply)


class FakeClient:
    def __init__(self, **kwargs):
        self.models = FakeModels(**kwargs)


def make_image(tmp_path):
    image = tmp_path / "r.jpg"
    image.write_bytes(b"not really a jpeg")
    return image


def test_valid_json_becomes_receipt_fields(tmp_path):
    client = FakeClient(reply='{"merchant": "MR D.I.Y.", "date": "2019-01-12", "total": 33.9}')
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache")
    fields, info = extractor.extract(make_image(tmp_path))
    assert fields.merchant == "MR D.I.Y."
    assert fields.date == date(2019, 1, 12)
    assert fields.total == 33.9
    assert info["error"] is None


def test_invalid_json_is_reported_not_crashed(tmp_path):
    client = FakeClient(reply='{"merchant": "X", "total": "a lot"}')
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache")
    fields, info = extractor.extract(make_image(tmp_path))
    assert fields.total is None
    assert info["error"].startswith("invalid_json")


def test_api_error_is_reported_not_crashed(tmp_path):
    client = FakeClient(error=RuntimeError("429 quota exceeded"))
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache")
    fields, info = extractor.extract(make_image(tmp_path))
    assert fields.merchant is None
    assert "429" in info["error"]


def test_second_call_uses_cache(tmp_path):
    client = FakeClient(reply='{"merchant": "A", "date": null, "total": 1.0}')
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache")
    image = make_image(tmp_path)
    extractor.extract(image, receipt_id="000")
    _, info = extractor.extract(image, receipt_id="000")
    assert client.models.calls == 1          # API was called only once
    assert info["cached"] is True
