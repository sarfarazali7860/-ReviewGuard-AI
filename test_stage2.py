"""Stage 2 tests: CSV loading, statistics, sentiment and the upload endpoint.

The CSV files below are tiny made-up examples that exist only to test the code paths.
They say nothing about how accurate your model is.
Tests work with any saved model (they check structure and arithmetic, not specific labels).

Run:  python -m pytest -v
"""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from app import create_app
from services.analysis_service import (AnalysisStore, ReviewFileError, analyse_reviews, load_reviews_csv)
from services.model_service import ModelService
from services.sentiment_service import SentimentService


def make_csv(rows, columns=("category", "rating", "label", "text_")):
    return pd.DataFrame(rows, columns=list(columns)).to_csv(index=False).encode("utf-8")


GOOD_ROWS = [
    ["Books_5", 5, "OR", "I read this over a weekend and loved the characters, although the ending felt rushed."],
    ["Books_5", 1, "CG", "Terrible book. I hate it. Awful story and the pages were damaged when it arrived."],
    ["Books_5", 3, "OR", "It was okay. Shipping took a week and the cover is a bit different from the photo."],
    ["Books_5", 4, "CG", "This product is great. I love this product. Very good product, highly recommended."],
]


@pytest.fixture(scope="module")
def model():
    return ModelService(config.MODEL_PATH, config.MODEL_DOMAIN_NOTE)


@pytest.fixture(scope="module")
def sentiment():
    return SentimentService()


@pytest.fixture(scope="module")
def client():
    return create_app().test_client()


def upload(client, data, name="reviews.csv"):
    return client.post("/api/analyze-csv", data={"file": (io.BytesIO(data), name)},
                       content_type="multipart/form-data")


# --------------------------------------------------------------- loading
def test_load_finds_columns_and_dimensions():
    loaded = load_reviews_csv(make_csv(GOOD_ROWS))
    assert (loaded.file_rows, loaded.file_columns) == (4, 4)
    assert loaded.text_column == "text_" and loaded.rating_column == "rating" and loaded.category_column == "category"
    assert list(loaded.df.columns) == ["text", "rating", "category"]


def test_column_names_are_case_insensitive_and_alternatives_work():
    csv = make_csv([["Great hotel stay with friendly staff", 5]], columns=("Review", "Stars"))
    loaded = load_reviews_csv(csv)
    assert loaded.text_column == "Review" and loaded.rating_column == "Stars"


def test_missing_text_column_gives_helpful_error():
    with pytest.raises(ReviewFileError, match="review text column"):
        load_reviews_csv(make_csv([[1, 2]], columns=("a", "b")))


@pytest.mark.parametrize("data", [b"", b"   \n  ", b"\x00\x01\x02"])
def test_empty_or_garbage_files_are_rejected(data):
    with pytest.raises(ReviewFileError):
        load_reviews_csv(data)


def test_header_only_file_is_rejected():
    with pytest.raises(ReviewFileError, match="no review rows"):
        load_reviews_csv(b"category,rating,label,text_\n")


def test_invalid_ratings_are_ignored_not_guessed():
    csv = make_csv([["good room and quiet street", 9], ["bad room and loud street", "abc"], ["fine room", 4]],
                   columns=("text_", "rating"))
    loaded = load_reviews_csv(csv)
    assert loaded.df["rating"].isna().tolist() == [True, True, False]


def test_latin1_file_is_read_with_a_note():
    data = "text_,rating\ncafé was lovely and the room was clean,5\n".encode("latin-1")
    loaded = load_reviews_csv(data)
    assert len(loaded.df) == 1 and any("Latin-1" in n for n in loaded.notes)


def test_large_file_is_truncated_and_user_is_told():
    csv = make_csv([[f"review number {i} about a nice product", 4] for i in range(30)], columns=("text_", "rating"))
    loaded = load_reviews_csv(csv, max_rows=10)
    assert loaded.truncated and len(loaded.df) == 10 and loaded.file_rows == 30
    assert any("only the first 10" in n for n in loaded.notes)


# -------------------------------------------------------------- analysis
def test_statistics_are_consistent(model, sentiment):
    out = analyse_reviews(load_reviews_csv(make_csv(GOOD_ROWS)), model, sentiment)
    s = out["summary"]
    assert s["total_reviews_extracted"] == 4 and s["analysed"] == 4 and s["skipped"] == 0
    assert s["potentially_fake"] + s["likely_genuine"] == s["analysed"]
    assert abs(s["fake_percentage"] + s["genuine_percentage"] - 100) < 0.05
    assert s["average_rating"] == 3.25 and s["rated_reviews"] == 4
    assert s["rating_distribution"] == {"1": 1, "2": 0, "3": 1, "4": 1, "5": 1}
    assert s["category"] == "Books_5" and s["file"]["rows"] == 4 and s["file"]["columns"] == 4
    if sentiment.available:
        sc = s["sentiment"]
        assert sc["positive"] + sc["negative"] + sc["neutral"] == 4


def test_nothing_analysable_means_no_division_by_zero(model, sentiment):
    csv = make_csv([["!!!", 5], ["???", 1], ["", 3]], columns=("text_", "rating"))
    s = analyse_reviews(load_reviews_csv(csv), model, sentiment)["summary"]
    assert s["analysed"] == 0 and s["skipped"] == 3
    assert s["fake_percentage"] is None and s["genuine_percentage"] is None
    assert any("No review could be analysed" in m for m in s["messages"])


def test_file_without_rating_or_category(model, sentiment):
    csv = make_csv([["A calm quiet room with a lovely view", ], ["The staff were slow but polite", ]], columns=("text_",))
    s = analyse_reviews(load_reviews_csv(csv), model, sentiment)["summary"]
    assert s["average_rating"] is None and s["category"] is None and s["rated_reviews"] == 0


def test_multiple_categories_are_summarised(model, sentiment):
    rows = [["Books_5", 5, "x", "I enjoyed the story very much"], ["Toys_5", 2, "x", "The toy broke after one day"]]
    s = analyse_reviews(load_reviews_csv(make_csv(rows)), model, sentiment)["summary"]
    assert s["category"] == "2 categories" and set(s["category_distribution"]) == {"Books_5", "Toys_5"}


# ------------------------------------------------------------- sentiment
def test_sentiment_labels(sentiment):
    if not sentiment.available:
        pytest.skip("vaderSentiment is not installed")
    assert sentiment.classify("I love this, it is wonderful")[0] == "Positive"
    assert sentiment.classify("Terrible, awful, I hate it")[0] == "Negative"
    assert sentiment.classify("It arrived on Tuesday")[0] == "Neutral"


# ----------------------------------------------------------------- store
def test_store_keeps_newest_items_only():
    store = AnalysisStore(max_items=2, ttl_seconds=60)
    ids = [store.put(pd.DataFrame({"a": [i]}), {"n": i}) for i in range(3)]
    assert store.get(ids[0]) is None and store.get(ids[1]) is not None and store.get(ids[2]) is not None


def test_store_expires_old_items():
    store = AnalysisStore(max_items=5, ttl_seconds=0.01)
    key = store.put(pd.DataFrame({"a": [1]}), {})
    import time
    time.sleep(0.05)
    assert store.get(key) is None


# -------------------------------------------------------------------- API
def test_api_upload_returns_summary_and_preview(client):
    r = upload(client, make_csv(GOOD_ROWS))
    data = r.get_json()
    assert r.status_code == 200
    assert len(data["analysis_id"]) == 32 and len(data["preview"]) == 4
    s = data["summary"]
    assert s["potentially_fake"] + s["likely_genuine"] == s["analysed"] == 4
    assert "not verified facts" in data["disclaimer"]
    assert {"text", "rating", "label_text", "confidence", "sentiment"} <= set(data["preview"][0])


def test_api_response_is_valid_json_without_nan(client):
    r = upload(client, make_csv([["!!!", ""], ["good clean room", ""]], columns=("text_", "rating")))
    assert r.status_code == 200
    assert b"NaN" not in r.data


@pytest.mark.parametrize("name", ["reviews.txt", "reviews.xlsx", "evil.csv.exe"])
def test_api_rejects_non_csv_names(client, name):
    assert upload(client, make_csv(GOOD_ROWS), name).status_code == 400


def test_api_without_file_is_400(client):
    assert client.post("/api/analyze-csv").status_code == 400
    assert client.post("/api/analyze-csv", data={}, content_type="multipart/form-data").status_code == 400


def test_api_bad_csv_is_400_with_message(client):
    r = upload(client, b"just,some\n1,2\n")
    assert r.status_code == 400 and "review text column" in r.get_json()["error"]


def test_api_too_large_is_413():
    app = create_app()
    app.config["MAX_CONTENT_LENGTH"] = 1000
    r = app.test_client().post("/api/analyze-csv", data={"file": (io.BytesIO(b"text_\n" + b"x" * 5000), "big.csv")},
                               content_type="multipart/form-data")
    assert r.status_code == 413


def test_api_html_in_reviews_is_returned_as_plain_text(client):
    r = upload(client, make_csv([["<script>alert(1)</script> nice room", 5]], columns=("text_", "rating")))
    assert r.status_code == 200
    assert r.get_json()["preview"][0]["text"].startswith("<script>")        # kept as text; the page shows it with textContent


def test_api_without_model_returns_503(tmp_path):
    c = create_app(model_path=tmp_path / "missing.pkl").test_client()
    assert upload(c, make_csv(GOOD_ROWS)).status_code == 503
