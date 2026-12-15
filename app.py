"""ReviewGuard AI - Flask application.

Pages   : /  (home)   /dashboard   /reviews   /about
API     : /api/health  /api/model-info  /api/analyze-text  /api/analyze-csv
          /api/analysis/<id>  /api/analysis/<id>/reviews  /api/analyze-paste

Run it:   python app.py        then open  http://127.0.0.1:5000
"""
import math
import os
import re

import pandas as pd
from flask import Flask, Response, jsonify, redirect, render_template, request, url_for

import config
from services.analysis_service import (AnalysisStore, ReviewFileError, analyse_reviews, load_reviews_csv,
                                       load_reviews_text)
from services.model_service import ModelLoadError, ModelService
from services.sentiment_service import SentimentService
from services.pdf_report import build_pdf
from services.report_service import build_report_csv

DISCLAIMER = ("Predictions show language patterns learned from the training data. "
              "They are not verified facts.")
_ID_RE = re.compile(r"^[0-9a-f]{32}$")          # analysis ids are 32 hex characters
_FILTERS = {"all", "fake", "genuine", "skipped"}
_SENTIMENTS = {"all", "positive", "negative", "neutral"}

_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")


def _plain(value):
    """Make a value safe for JSON: numpy numbers -> Python, NaN/NA -> None."""
    if value is None:
        return None
    if value is pd.NA or value is pd.NaT:
        return None
    try:
        if value != value:                 # NaN check
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _clean_filename(name: str) -> str:
    """A file name that is safe to display (no folders, no control characters)."""
    name = os.path.basename((name or "").replace("\\", "/"))
    name = "".join(ch for ch in name if ch.isprintable())
    return name[:120] or "uploaded.csv"


def _int_arg(name, default, low, high):
    """Read an integer query parameter; returns (value, error_message)."""
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default, None
    try:
        value = int(raw)
    except ValueError:
        return None, f"'{name}' must be a whole number."
    if not low <= value <= high:
        return None, f"'{name}' must be between {low} and {high}."
    return value, None


def create_app(model_path=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH

    # Load the model ONCE when the server starts (not on every request).
    model, model_error = None, None
    try:
        model = ModelService(model_path or config.MODEL_PATH, config.MODEL_DOMAIN_NOTE)
    except ModelLoadError as exc:
        model_error = str(exc)
        app.logger.error("Model not loaded: %s", model_error)

    sentiment = SentimentService()
    store = AnalysisStore()

    def model_card():
        """Short, honest description of the model for the pages."""
        if model is None:
            return None
        info = model.info()
        m = info.get("metrics_from_training_notebook") or {}
        return {"model_name": info["model_name"], "trained_on": info["trained_on"],
                "test_accuracy": m.get("Accuracy"), "test_f1": m.get("F1-score"),
                "note": info["note"]}

    def last_analysis_id():
        """The most recent analysis of this browser (kept in a cookie), if it still exists."""
        cid = request.cookies.get("last_analysis")
        return cid if cid and _ID_RE.match(cid) and store.get(cid) else None

    def my_analysis_ids():
        """Ids of this browser's recent analyses that still exist (kept in a cookie, newest first)."""
        raw = request.cookies.get("my_analyses", "")
        ids = [i for i in raw.split(",") if _ID_RE.match(i)][:6]
        return [i for i in ids if store.get(i)]

    @app.context_processor
    def inject_globals():
        return {"model_ready": model is not None,
                "nav_analysis_id": last_analysis_id(),
                "disclaimer": DISCLAIMER}

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = _CSP
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def error_page(code, title, message):
        return render_template("error.html", code=code, title=title, message=message), code

    # ----------------------------------------------------------------- pages
    @app.get("/")
    def home():
        return render_template("index.html", model=model_card(), active="home")

    @app.get("/compare")
    def compare():
        return render_template("compare.html", active="compare")

    @app.get("/about")
    def about():
        return render_template("about.html", model=model_card(), active="about")

    @app.get("/dashboard")
    @app.get("/dashboard/<analysis_id>")
    def dashboard(analysis_id=None):
        if analysis_id is None:
            last = last_analysis_id()
            if last:
                return redirect(url_for("dashboard", analysis_id=last))
            return render_template("dashboard.html", analysis_id=None, active="dashboard")
        if not _ID_RE.match(analysis_id) or store.get(analysis_id) is None:
            return error_page(404, "Analysis not found",
                              "This analysis does not exist or has expired. Results are kept for one hour.")
        return render_template("dashboard.html", analysis_id=analysis_id, active="dashboard")

    @app.get("/reviews")
    @app.get("/reviews/<analysis_id>")
    def reviews(analysis_id=None):
        if analysis_id is None:
            last = last_analysis_id()
            if last:
                return redirect(url_for("reviews", analysis_id=last))
            return render_template("reviews.html", analysis_id=None, active="reviews")
        if not _ID_RE.match(analysis_id) or store.get(analysis_id) is None:
            return error_page(404, "Analysis not found",
                              "This analysis does not exist or has expired. Results are kept for one hour.")
        return render_template("reviews.html", analysis_id=analysis_id, active="reviews")

    # ------------------------------------------------------------------- API
    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok" if model else "degraded",
                        "model_loaded": model is not None,
                        "error": model_error})

    @app.get("/api/model-info")
    def model_info():
        if model is None:
            return jsonify({"error": model_error}), 503
        return jsonify(model.info())

    @app.post("/api/analyze-text")
    def analyze_text():
        """Quick test endpoint. Body: {"texts": ["review one", "review two"]}"""
        if model is None:
            return jsonify({"error": "Model is not available.", "detail": model_error}), 503

        data = request.get_json(silent=True)
        texts = data.get("texts") if isinstance(data, dict) else None
        if not isinstance(texts, list) or not texts:
            return jsonify({"error": "Send JSON like {\"texts\": [\"review one\", \"review two\"]}."}), 400
        if len(texts) > config.MAX_REVIEWS_PER_REQUEST:
            return jsonify({"error": f"At most {config.MAX_REVIEWS_PER_REQUEST} reviews per request."}), 400
        if not all(isinstance(t, str) for t in texts):
            return jsonify({"error": "Every item in 'texts' must be a string."}), 400
        if any(len(t) > config.MAX_REVIEW_CHARS for t in texts):
            return jsonify({"error": f"A review is longer than {config.MAX_REVIEW_CHARS} characters."}), 400

        results = model.predict_texts(texts)
        for r, t in zip(results, texts):
            r["text"] = t
        analysed = [r for r in results if r["prediction"] is not None]
        fake = sum(r["prediction"] == "Fake" for r in analysed)
        total = len(analysed)
        summary = {
            "submitted": len(texts),
            "analysed": total,
            "skipped": len(texts) - total,
            "potentially_fake": fake,
            "likely_genuine": total - fake,
            # computed from the real predictions; None when nothing could be analysed
            "fake_percentage": round(fake / total * 100, 2) if total else None,
            "genuine_percentage": round((total - fake) / total * 100, 2) if total else None,
        }
        return jsonify({"summary": summary, "results": results, "disclaimer": DISCLAIMER})

    def analyse_and_respond(loaded, source):
        """Run the model on loaded reviews, store the result and build the JSON answer."""
        result = analyse_reviews(loaded, model, sentiment)
        df, summary = result["df"], result["summary"]
        summary["source"] = source
        analysis_id = store.put(df, summary)

        preview = []
        for row in df.head(10).to_dict("records"):
            text = row["text"] if len(row["text"]) <= 300 else row["text"][:300] + "..."
            preview.append({"text": text, "rating": _plain(row["rating"]), "category": _plain(row["category"]),
                            "label_text": row["label_text"], "confidence": _plain(row["confidence"]),
                            "sentiment": _plain(row["sentiment"])})
        card = model_card()
        response = jsonify({
            "analysis_id": analysis_id,
            "redirect_url": url_for("dashboard", analysis_id=analysis_id),
            "summary": summary,
            "preview": preview,
            "model": {"model_name": card["model_name"], "trained_on": card["trained_on"]},
            "disclaimer": DISCLAIMER,
        })
        # remember the newest analysis so the sidebar links work (the id cannot be guessed)
        response.set_cookie("last_analysis", analysis_id, max_age=config.ANALYSIS_STORE_TTL_SECONDS,
                            httponly=True, samesite="Lax")
        mine = ",".join(([analysis_id] + [i for i in my_analysis_ids() if i != analysis_id])[:6])
        response.set_cookie("my_analyses", mine, max_age=config.ANALYSIS_STORE_TTL_SECONDS,
                            httponly=True, samesite="Lax")
        return response

    @app.post("/api/analyze-csv")
    def analyze_csv():
        """Upload a CSV of reviews (form field "file"). Returns statistics from the real model."""
        if model is None:
            return jsonify({"error": "Model is not available.", "detail": model_error}), 503

        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return jsonify({"error": "Choose a CSV file to upload (form field 'file')."}), 400
        if not upload.filename.lower().endswith(".csv"):
            return jsonify({"error": "Only .csv files are accepted."}), 400

        data = upload.read(config.MAX_CONTENT_LENGTH + 1)      # kept in memory, never saved to disk
        try:
            loaded = load_reviews_csv(data, config.MAX_CSV_ROWS)
        except ReviewFileError as exc:
            return jsonify({"error": str(exc)}), 400

        return analyse_and_respond(loaded, {"type": "csv", "name": _clean_filename(upload.filename)})

    @app.get("/api/analysis/<analysis_id>")
    def analysis_summary(analysis_id):
        entry = store.get(analysis_id) if _ID_RE.match(analysis_id) else None
        if entry is None:
            return jsonify({"error": "Analysis not found or expired."}), 404
        return jsonify({"analysis_id": analysis_id, "summary": entry["summary"],
                        "model": model_card(), "disclaimer": DISCLAIMER})

    @app.get("/api/analysis/<analysis_id>/report.pdf")
    def analysis_report_pdf(analysis_id):
        """Download a short PDF summary (numbers and charts only, no review text)."""
        entry = store.get(analysis_id) if _ID_RE.match(analysis_id) else None
        if entry is None:
            return jsonify({"error": "Analysis not found or expired."}), 404
        card = model_card() or {"model_name": "unknown", "trained_on": "unknown"}
        data = build_pdf(entry["summary"], card, DISCLAIMER)
        resp = Response(data, mimetype="application/pdf")
        resp.headers["Content-Disposition"] = f'attachment; filename="reviewguard_summary_{analysis_id[:8]}.pdf"'
        return resp

    @app.get("/api/analyses")
    def list_my_analyses():
        """This browser's recent analyses (from its own cookie), for the Compare page."""
        items = []
        for aid in my_analysis_ids():
            s = store.get(aid)["summary"]
            items.append({"id": aid, "name": (s.get("source") or {}).get("name") or "analysis",
                          "type": (s.get("source") or {}).get("type"), "analysed": s["analysed"],
                          "total": s["total_reviews_extracted"], "fake_percentage": s["fake_percentage"]})
        return jsonify({"analyses": items})

    @app.post("/api/check-review")
    def check_review():
        """Check ONE review and answer immediately (nothing is stored)."""
        if model is None:
            return jsonify({"error": "Model is not available.", "detail": model_error}), 503
        data = request.get_json(silent=True)
        text = data.get("text") if isinstance(data, dict) else None
        if not isinstance(text, str) or not text.strip():
            return jsonify({"error": "Type or paste one review to check."}), 400
        text = text.strip()
        if len(text) > config.MAX_REVIEW_CHARS:
            return jsonify({"error": f"The review is longer than {config.MAX_REVIEW_CHARS} characters."}), 400
        r = model.predict_texts([text])[0]
        senti = sentiment.classify(text)[0] if (sentiment.available and r["prediction"] is not None) else None
        return jsonify({"label_text": r["label_text"], "prediction": r["prediction"],
                        "probability_fake": r["probability_fake"], "confidence": r["confidence"],
                        "sentiment": senti, "disclaimer": DISCLAIMER})

    @app.get("/api/analysis/<analysis_id>/report.csv")
    def analysis_report(analysis_id):
        """Download every review with its prediction as a CSV file (formula-injection safe)."""
        entry = store.get(analysis_id) if _ID_RE.match(analysis_id) else None
        if entry is None:
            return jsonify({"error": "Analysis not found or expired."}), 404
        resp = Response(build_report_csv(entry["df"]), mimetype="text/csv")
        resp.headers["Content-Type"] = "text/csv; charset=utf-8"
        resp.headers["Content-Disposition"] = f'attachment; filename="reviewguard_report_{analysis_id[:8]}.csv"'
        return resp

    @app.get("/api/analysis/<analysis_id>/reviews")
    def analysis_reviews(analysis_id):
        """Review details with paging, filter and search.

        Query: page (1..), per_page (1..100), filter (all|fake|genuine|skipped),
               sentiment (all|positive|negative|neutral), q (search text, max 100 characters)
        """
        entry = store.get(analysis_id) if _ID_RE.match(analysis_id) else None
        if entry is None:
            return jsonify({"error": "Analysis not found or expired."}), 404

        page, err = _int_arg("page", 1, 1, 10**6)
        if err:
            return jsonify({"error": err}), 400
        per_page, err = _int_arg("per_page", 20, 1, 100)
        if err:
            return jsonify({"error": err}), 400
        which = request.args.get("filter", "all").lower()
        senti = request.args.get("sentiment", "all").lower()
        if which not in _FILTERS:
            return jsonify({"error": "'filter' must be one of: " + ", ".join(sorted(_FILTERS)) + "."}), 400
        if senti not in _SENTIMENTS:
            return jsonify({"error": "'sentiment' must be one of: " + ", ".join(sorted(_SENTIMENTS)) + "."}), 400
        q = (request.args.get("q") or "").strip()
        if len(q) > 100:
            return jsonify({"error": "Search text can have at most 100 characters."}), 400

        df = entry["df"]
        mask = pd.Series(True, index=df.index)                               # start with every row
        if which == "fake":
            mask &= df["prediction"] == "Fake"
        elif which == "genuine":
            mask &= df["prediction"] == "Genuine"
        elif which == "skipped":
            mask &= df["prediction"].isna()
        if senti != "all":
            mask &= df["sentiment"] == senti.capitalize()
        if q:
            mask &= df["text"].str.contains(q, case=False, regex=False, na=False)   # plain-text search

        view = df[mask]
        total = len(view)
        pages = max(1, math.ceil(total / per_page))
        page = min(page, pages)
        chunk = view.iloc[(page - 1) * per_page: page * per_page]

        items = []
        for idx, row in chunk.iterrows():
            items.append({
                "row": int(idx) + 1,
                "text": row["text"],
                "rating": _plain(row["rating"]),
                "category": _plain(row["category"]),
                "prediction": _plain(row["prediction"]),
                "label_text": row["label_text"],
                "confidence": _plain(row["confidence"]),
                "probability_fake": _plain(row["probability_fake"]),
                "sentiment": _plain(row["sentiment"]),
            })
        return jsonify({"total": total, "page": page, "pages": pages, "per_page": per_page,
                        "filter": which, "sentiment": senti, "q": q, "items": items,
                        "has_category": entry["summary"]["file"]["category_column"] is not None,
                        "has_rating": entry["summary"]["file"]["rating_column"] is not None})

    @app.post("/api/analyze-paste")
    def analyze_paste():
        """Reviews pasted by the user. Body: {"text": "review one\\nreview two"} (one review per line)."""
        if model is None:
            return jsonify({"error": "Model is not available.", "detail": model_error}), 503
        data = request.get_json(silent=True)
        raw = data.get("text") if isinstance(data, dict) else None
        try:
            loaded = load_reviews_text(raw, config.MAX_CSV_ROWS)
        except ReviewFileError as exc:
            return jsonify({"error": str(exc)}), 400
        return analyse_and_respond(loaded, {"type": "paste", "name": "Pasted reviews"})

    # -------------------------------------------------------------- errors
    def wants_json():
        return request.path.startswith("/api/")

    @app.errorhandler(413)
    def too_large(_):
        if wants_json():
            return jsonify({"error": "Request is too large."}), 413
        return error_page(413, "File too large", "The upload is larger than the 5 MB limit.")

    @app.errorhandler(404)
    def not_found(_):
        if wants_json():
            return jsonify({"error": "Not found."}), 404
        return error_page(404, "Page not found", "That page does not exist.")

    @app.errorhandler(405)
    def not_allowed(_):
        if wants_json():
            return jsonify({"error": "Method not allowed."}), 405
        return error_page(405, "Not allowed", "That action is not allowed on this page.")

    @app.errorhandler(500)
    def server_error(exc):
        app.logger.error("Unhandled error: %r", getattr(exc, "original_exception", exc))   # details only in the log
        if wants_json():
            return jsonify({"error": "Internal server error."}), 500
        return error_page(500, "Something went wrong", "An unexpected error happened on the server.")

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=config.DEBUG)
