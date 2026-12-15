"""Stage 8 tests: extra charts data, single-review check, compare list, PDF summary, new page elements."""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from services.pdf_report import _safe, build_pdf

PASTE = "\n".join(["I read this over a weekend and enjoyed the characters, ending felt rushed.",
                   "This product is great. I love this product. Very good product, highly recommended.",
                   "Shipping took a week and the cover differs from the photo, otherwise fine.",
                   "!!! ???"] + [f"Review number {i} was short but fine for the price I paid" for i in range(8)])


@pytest.fixture()
def client():
    return create_app().test_client()


def paste(client, text=PASTE):
    r = client.post("/api/analyze-paste", json={"text": text})
    assert r.status_code == 200
    return r.get_json()


# ------------------------------------------------------------------ extra chart data
def test_length_distribution_adds_up(client):
    s = paste(client)["summary"]
    ld = s["length_distribution"]
    assert len(ld["buckets"]) == len(ld["fake"]) == len(ld["genuine"]) == 5
    assert sum(ld["fake"]) == s["potentially_fake"] and sum(ld["genuine"]) == s["likely_genuine"]


def test_top_words_shape_and_counts(client):
    s = paste(client)["summary"]
    for key, total in (("fake", s["potentially_fake"]), ("genuine", s["likely_genuine"])):
        words = s["top_words"][key]
        assert len(words) <= 10
        for w, n in words:
            assert isinstance(w, str) and w.isalpha() and 1 <= n <= total       # a word counts once per review
        assert [n for _, n in words] == sorted([n for _, n in words], reverse=True)


# ------------------------------------------------------------------ single review check
def test_check_review_returns_real_model_output(client):
    r = client.post("/api/check-review", json={"text": "I read this over a weekend and enjoyed the characters."})
    d = r.get_json()
    assert r.status_code == 200 and d["prediction"] in ("Fake", "Genuine")
    assert d["label_text"] in ("Likely Genuine", "Potentially Fake")
    assert 0 <= d["probability_fake"] <= 1 and 0.5 <= d["confidence"] <= 1
    assert d["sentiment"] in (None, "Positive", "Negative", "Neutral")


def test_check_review_matches_batch_prediction(client):
    text = "This product is great. I love this product. Very good product, highly recommended."
    one = client.post("/api/check-review", json={"text": text}).get_json()
    batch = client.post("/api/analyze-text", json={"texts": [text]}).get_json()["results"][0]
    assert one["prediction"] == batch["prediction"]
    assert one["probability_fake"] == pytest.approx(batch["probability_fake"])


def test_check_review_symbols_not_analysable(client):
    d = client.post("/api/check-review", json={"text": "!!! ???"}).get_json()
    assert d["label_text"] == "Not analysable" and d["probability_fake"] is None and d["sentiment"] is None


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "   "}, {"text": 5}, {"text": ["a"]}, {"text": "x" * 5001}])
def test_check_review_bad_input(client, body):
    assert client.post("/api/check-review", json=body).status_code == 400


def test_check_review_stores_nothing(client):
    client.post("/api/check-review", json={"text": "fine product works well"})
    assert client.get("/api/analyses").get_json()["analyses"] == []


# ------------------------------------------------------------------ compare
def test_analyses_list_is_per_browser_and_newest_first(client):
    assert client.get("/api/analyses").get_json()["analyses"] == []
    a = paste(client)["analysis_id"]
    b = paste(client, "Another set of reviews that are fine.\nSecond one also fine and short.")["analysis_id"]
    items = client.get("/api/analyses").get_json()["analyses"]
    assert [i["id"] for i in items] == [b, a]
    assert items[0]["name"] == "Pasted reviews" and items[0]["analysed"] == 2
    other = create_app().test_client()
    assert other.get("/api/analyses").get_json()["analyses"] == []            # another browser sees nothing


def test_analyses_cookie_junk_is_ignored(client):
    client.set_cookie("my_analyses", "../../etc/passwd,zzz," + "0" * 32)
    assert client.get("/api/analyses").get_json()["analyses"] == []


def test_analyses_list_is_capped_at_six(client):
    for _ in range(8):
        paste(client)
    assert len(client.get("/api/analyses").get_json()["analyses"]) == 6


def test_compare_page_and_nav(client):
    html = client.get("/compare").data.decode()
    assert client.get("/compare").status_code == 200 and "pick-a" in html and 'href="/compare"' in client.get("/").data.decode()


# ------------------------------------------------------------------ PDF
def test_pdf_download(client):
    rid = paste(client)["analysis_id"]
    r = client.get(f"/api/analysis/{rid}/report.pdf")
    assert r.status_code == 200 and r.data.startswith(b"%PDF") and len(r.data) > 1500
    assert r.headers["Content-Disposition"] == f'attachment; filename="reviewguard_summary_{rid[:8]}.pdf"'
    assert r.headers["Content-Type"].startswith("application/pdf")


def test_pdf_unknown_id_404(client):
    assert client.get("/api/analysis/" + "0" * 32 + "/report.pdf").status_code == 404
    assert client.get("/api/analysis/xyz/report.pdf").status_code == 404


def test_pdf_with_nothing_analysable_and_odd_source_name(client):
    data = pd.DataFrame([["!!!", 5]], columns=["text_", "rating"]).to_csv(index=False).encode()
    a = client.post("/api/analyze-csv", data={"file": (io.BytesIO(data), "<b>é漢 &x.csv")}, content_type="multipart/form-data").get_json()
    r = client.get(f"/api/analysis/{a['analysis_id']}/report.pdf")
    assert r.status_code == 200 and r.data.startswith(b"%PDF")


def test_pdf_text_is_escaped():
    assert _safe("<b>x</b> & é漢") == "&lt;b&gt;x&lt;/b&gt; &amp; é?"
    assert _safe(None) == ""


def test_pdf_function_direct():
    s = {"total_reviews_extracted": 0, "analysed": 0, "skipped": 0, "potentially_fake": 0, "fake_percentage": None,
         "likely_genuine": 0, "genuine_percentage": None, "average_rating": None, "rated_reviews": 0,
         "rating_distribution": {}, "sentiment": {"available": False}, "category": None, "messages": ["m"], "file": {}}
    assert build_pdf(s, {"model_name": "m", "trained_on": "t"}, "d").startswith(b"%PDF")


# ------------------------------------------------------------------ page elements
def test_new_buttons_and_tabs_present(client):
    home = client.get("/").data.decode()
    assert "btn-sample" in home and "tab-one" in home and "one-text" in home and "not real customer reviews" in home
    rid = paste(client)["analysis_id"]
    dash = client.get(f"/dashboard/{rid}").data.decode()
    assert f"/api/analysis/{rid}/report.pdf" in dash and "ch-len" in dash and "ch-words" in dash
