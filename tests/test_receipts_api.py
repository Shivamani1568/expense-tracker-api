"""Tests for POST /receipts/extract with a FAKE reader (no OCR, no model),
so they are fast and test only the web layer."""
import io

import pytest

import app as app_module


class FakeReader:
    def __init__(self, draft=None, error=None):
        self.draft, self.error, self.paths = draft, error, []

    def extract(self, image_path):
        self.paths.append(image_path)
        if self.error:
            raise self.error
        return self.draft


@pytest.fixture
def fake_reader(client):
    reader = FakeReader(draft={"amount": 9.0, "date": "2018-12-25",
                               "description": "BOOK TA .K SDN BHD",
                               "category": "Education", "needs_review": []})
    app_module.app.config["RECEIPT_READER"] = reader
    yield reader
    app_module.app.config.pop("RECEIPT_READER", None)


def upload(client, name="r.jpg", data=b"fake image bytes"):
    return client.post("/receipts/extract",
                       data={"image": (io.BytesIO(data), name)},
                       content_type="multipart/form-data")


def test_returns_draft_and_saves_nothing(client, fake_reader):
    resp = upload(client)
    assert resp.status_code == 200
    assert resp.get_json()["amount"] == 9.0
    assert client.get("/expenses").get_json() == []      # draft only, nothing saved


def test_temp_file_is_deleted(client, fake_reader):
    import os
    upload(client)
    assert not os.path.exists(fake_reader.paths[0])


def test_missing_file_is_400(client, fake_reader):
    resp = client.post("/receipts/extract", data={}, content_type="multipart/form-data")
    assert resp.status_code == 400


def test_wrong_file_type_is_400(client, fake_reader):
    assert upload(client, name="notes.pdf").status_code == 400


def test_too_large_is_413(client, fake_reader):
    resp = upload(client, data=b"x" * (6 * 1024 * 1024))
    assert resp.status_code == 413


def test_reader_failure_is_422_not_crash(client):
    app_module.app.config["RECEIPT_READER"] = FakeReader(error=ValueError("blurry"))
    try:
        resp = upload(client)
    finally:
        app_module.app.config.pop("RECEIPT_READER", None)
    assert resp.status_code == 422
