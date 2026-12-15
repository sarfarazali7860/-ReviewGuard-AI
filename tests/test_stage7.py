"""Stage 7 tests: pasted reviews (one per line) and removal of the URL feature."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from services.analysis_service import ReviewFileError, load_reviews_text

PASTE = ("I read this over a weekend and enjoyed the characters.\n\n"
         "  This product is great. I love this product. Very good product.  \r\n"
         "=SUM(1+1) shipping took a week and the cover differs\n"
         "!!! ???\n")


@pytest.fixture()
def client():
    return create_app().test_client()


def test_loader_splits_lines_and_ignores_blanks():
    lr = load_reviews_text(PASTE)
    assert list(lr.df["text"]) == ["I read this over a weekend and enjoyed the characters.",
                                   "This product is great. I love this product. Very good product.",
                                   "=SUM(1+1) shipping took a week and the cover differs", "!!! ???"]
    assert lr.file_rows == 4 and lr.file_columns == 1 and lr.rating_column is None and not lr.truncated
    assert lr.df["rating"].isna().all()


@pytest.mark.parametrize("bad", ["", "   \n \r\n ", None, 5, ["a"]])
def test_loader_rejects_empty_or_wrong_type(bad):
    with pytest.raises(ReviewFileError):
        load_reviews_text(bad)


def test_loader_truncates():
    lr = load_reviews_text("\n".join(f"review {i}" for i in range(30)), max_rows=10)
    assert len(lr.df) == 10 and lr.truncated and lr.file_rows == 30 and any("first 10" in n for n in lr.notes)


def test_endpoint_full_flow(client):
    r = client.post("/api/analyze-paste", json={"text": PASTE})
    d = r.get_json()
    assert r.status_code == 200 and d["summary"]["total_reviews_extracted"] == 4
    assert d["summary"]["file"]["rows"] == 4 and d["summary"]["file"]["columns"] == 1
    assert d["summary"]["source"] == {"type": "paste", "name": "Pasted reviews"}
    assert d["summary"]["average_rating"] is None
    s = d["summary"]
    assert s["potentially_fake"] + s["likely_genuine"] + s["skipped"] == 4 and s["skipped"] >= 1
    assert client.get(d["redirect_url"]).status_code == 200
    assert client.get(f"/api/analysis/{d['analysis_id']}/reviews").get_json()["total"] == 4
    rep = client.get(f"/api/analysis/{d['analysis_id']}/report.csv").data.decode("utf-8-sig")
    assert "'=SUM(1+1)" in rep                                      # formula injection neutralised


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "  \n "}, {"text": 5}, {"texts": "x"}, [1, 2]])
def test_endpoint_bad_input_is_400(client, body):
    assert client.post("/api/analyze-paste", json=body).status_code == 400


def test_endpoint_not_json_is_400(client):
    assert client.post("/api/analyze-paste", data="plain", content_type="text/plain").status_code == 400


def test_huge_paste_is_rejected_with_413(client):
    big = "x" * (5 * 1024 * 1024 + 10)
    assert client.post("/api/analyze-paste", json={"text": big}).status_code == 413


def test_url_feature_is_gone(client):
    assert client.post("/api/analyze-url", json={"url": "https://example.com"}).status_code == 404
    html = client.get("/").data.decode()
    assert "product-url" not in html and "Paste reviews" in html and "paste-text" in html
    assert not (Path(__file__).resolve().parents[1] / "services" / "url_safety.py").exists()
