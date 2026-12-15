"""Stage 1 tests. They use YOUR real model file, so they check that the wiring works.
They do not measure accuracy: that was done in your training notebook.

Run:  python -m pytest -v
"""
import pickle
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from app import create_app
from services.model_service import ModelLoadError, ModelService, load_bundle
from services.text_preprocessing import clean_text, tokenize_clean


@pytest.fixture(scope="module")
def service():
    return ModelService(config.MODEL_PATH, config.MODEL_DOMAIN_NOTE)


@pytest.fixture(scope="module")
def client():
    return create_app().test_client()


# ----------------------------------------------------------- preprocessing
def test_clean_text_rules():
    assert clean_text("The ROOM was NOT clean!!! 5 stars") == "room not clean stars"
    assert clean_text("I don't like it") == "not like"          # n't -> not, stop-words removed
    assert "never" in tokenize_clean("We never came back")      # negations are kept


def test_clean_text_empty_cases():
    assert clean_text("") == ""
    assert clean_text("!!! ??? 123") == ""
    assert clean_text(None) == "none"  # str(None); callers must filter None before cleaning


# ------------------------------------------------------------------ model
def test_model_loaded_and_has_probabilities(service):
    info = service.info()
    assert info["supports_probability"] is True
    assert info["pipeline_steps"][0] == "TfidfVectorizer" and len(info["pipeline_steps"]) == 2
    assert info["vocabulary_size"] > 1000


def test_predictions_are_real_and_consistent(service):
    texts = ["The staff were friendly but the room was small and noisy at night.",
             "Amazing amazing perfect luxury hotel best ever stay recommend everyone!!!"]
    results = service.predict_texts(texts)
    assert len(results) == 2
    for r in results:
        assert r["label_text"] in ("Likely Genuine", "Potentially Fake")
        assert 0.0 <= r["confidence"] <= 1.0
        assert 0.0 <= r["probability_fake"] <= 1.0
        assert (r["prediction"] == "Fake") == (r["probability_fake"] >= 0.5) or r["confidence"] < 0.6


def test_same_input_same_output(service):
    t = ["Clean room, slow elevator, decent breakfast."]
    assert service.predict_texts(t) == service.predict_texts(t)


def test_unanalysable_reviews_are_not_guessed(service):
    results = service.predict_texts(["", "!!! ???", "the and of"])
    assert all(r["prediction"] is None and r["label_text"] == "Not analysable" for r in results)


def test_mixed_batch_keeps_order(service):
    results = service.predict_texts(["???", "Nice quiet room with a great view"])
    assert results[0]["prediction"] is None
    assert results[1]["prediction"] in ("Fake", "Genuine")


# ------------------------------------------------------------ safe loading
def test_missing_file_gives_clear_error(tmp_path):
    with pytest.raises(ModelLoadError, match="not found"):
        load_bundle(tmp_path / "nope.pkl")


def test_malicious_pickle_is_blocked(tmp_path):
    class Evil:
        def __reduce__(self):
            import os
            return (os.system, ("echo SHOULD-NOT-RUN",))
    bad = tmp_path / "evil.pkl"
    bad.write_bytes(pickle.dumps(Evil()))
    with pytest.raises(ModelLoadError):
        load_bundle(bad)


def test_wrong_format_is_rejected(tmp_path):
    bad = tmp_path / "list.pkl"
    bad.write_bytes(pickle.dumps([1, 2, 3]))
    with pytest.raises(ModelLoadError, match="expected format"):
        load_bundle(bad)


# -------------------------------------------------------------------- API
def test_health_and_info(client):
    assert client.get("/api/health").get_json()["model_loaded"] is True
    assert client.get("/api/model-info").status_code == 200


def test_analyze_text_summary_is_computed(client):
    r = client.post("/api/analyze-text", json={"texts": [
        "Room was small but clean and the staff were helpful.",
        "Best hotel ever amazing perfect wonderful luxury stay!!!",
        "???"]})
    data = r.get_json()
    assert r.status_code == 200
    s = data["summary"]
    assert s["submitted"] == 3 and s["skipped"] == 1 and s["analysed"] == 2
    assert s["potentially_fake"] + s["likely_genuine"] == s["analysed"]
    assert abs(s["fake_percentage"] + s["genuine_percentage"] - 100) < 0.05


def test_analyze_text_no_division_by_zero(client):
    s = client.post("/api/analyze-text", json={"texts": ["!!!"]}).get_json()["summary"]
    assert s["analysed"] == 0 and s["fake_percentage"] is None and s["genuine_percentage"] is None


@pytest.mark.parametrize("payload", [None, {}, {"texts": []}, {"texts": "abc"}, {"texts": [1, 2]},
                                      {"texts": ["x" * (config.MAX_REVIEW_CHARS + 1)]}])
def test_bad_input_returns_400(client, payload):
    r = client.post("/api/analyze-text", json=payload) if payload is not None else \
        client.post("/api/analyze-text", data="not json", content_type="text/plain")
    assert r.status_code == 400


def test_too_many_reviews(client):
    r = client.post("/api/analyze-text", json={"texts": ["good room"] * (config.MAX_REVIEWS_PER_REQUEST + 1)})
    assert r.status_code == 400


def test_app_starts_without_model_and_reports_it(tmp_path):
    app = create_app(model_path=tmp_path / "missing.pkl")
    c = app.test_client()
    assert c.get("/api/health").get_json()["status"] == "degraded"
    assert c.post("/api/analyze-text", json={"texts": ["hello there"]}).status_code == 503
    assert c.get("/").status_code == 200


def test_trained_on_prefers_text_saved_inside_the_model(service):
    # models saved by the CG/OR notebook carry their own "trained_on" text
    service.bundle["trained_on"] = "unit-test dataset"
    try:
        assert service.info()["trained_on"] == "unit-test dataset"
    finally:
        del service.bundle["trained_on"]
