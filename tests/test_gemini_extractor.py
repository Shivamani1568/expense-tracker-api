"""Test the Gemini extractor WITHOUT calling Google: we pass in a fake client.
This keeps CI free, fast and independent of the network."""
from datetime import date

from receipts.gemini_extractor import GeminiExtractor


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, reply=None, error=None, fail_times=None):
        self.reply, self.error, self.calls = reply, error, 0
        self.fail_times = fail_times      # fail this many times, then succeed

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.error and (self.fail_times is None or self.calls <= self.fail_times):
            raise self.error
        return FakeResponse(self.reply)


class QuotaError(Exception):
    code = 429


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
    client = FakeClient(error=RuntimeError("bad key"))
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache")
    fields, info = extractor.extract(make_image(tmp_path))
    assert fields.merchant is None
    assert "bad key" in info["error"]
    assert client.models.calls == 1       # not a temporary error: no retry


def test_second_call_uses_cache(tmp_path):
    client = FakeClient(reply='{"merchant": "A", "date": null, "total": 1.0}')
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache")
    image = make_image(tmp_path)
    extractor.extract(image, receipt_id="000")
    _, info = extractor.extract(image, receipt_id="000")
    assert client.models.calls == 1          # API was called only once
    assert info["cached"] is True


def test_rate_limit_is_retried_then_succeeds(tmp_path):
    waits = []
    client = FakeClient(reply='{"merchant": "A", "date": null, "total": 1.0}',
                        error=QuotaError("429"), fail_times=2)
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache",
                                sleep=waits.append)
    fields, info = extractor.extract(make_image(tmp_path))
    assert fields.total == 1.0 and info["error"] is None
    assert waits == [10.0, 20.0]          # waited longer each time


def test_rate_limit_gives_up_after_max_retries(tmp_path):
    client = FakeClient(error=QuotaError("429"))
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache",
                                max_retries=3, sleep=lambda s: None)
    _, info = extractor.extract(make_image(tmp_path))
    assert client.models.calls == 4       # 1 try + 3 retries
    assert info["code"] == 429


class ReadTimeout(Exception):
    pass


def test_timeout_is_retried(tmp_path):
    client = FakeClient(reply='{"merchant": "A", "date": null, "total": 2.0}',
                        error=ReadTimeout("took too long"), fail_times=1)
    extractor = GeminiExtractor(model="fake", client=client, cache_dir=tmp_path / "cache",
                                sleep=lambda s: None)
    fields, info = extractor.extract(make_image(tmp_path))
    assert fields.total == 2.0 and client.models.calls == 2
