"""Stage 6 tests: CSV report, formula-injection protection, .env loading, safe errors."""
import csv
import io
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app
from services.report_service import COLUMNS, neutralise_cell

ROWS = [["Books_5", 5, "OR", "I read this over a weekend and enjoyed the characters."],
        ["Books_5", 1, "CG", "=HYPERLINK(\"http://evil.example\",\"click\") great product I love this product"],
        ["Books_5", 3, "OR", "+1+1 shipping took a week, cover differs"],
        ["Books_5", 4, "OR", "@SUM(1+1) fine book, one comma, and \"quotes\"\nnew line"],
        ["Books_5", 2, "OR", "!!! ???"]]


@pytest.fixture()
def client():
    return create_app().test_client()


@pytest.fixture()
def analysis(client):
    data = pd.DataFrame(ROWS, columns=["category", "rating", "label", "text_"]).to_csv(index=False).encode()
    r = client.post("/api/analyze-csv", data={"file": (io.BytesIO(data), "t.csv")}, content_type="multipart/form-data")
    assert r.status_code == 200
    return r.get_json()


def read_report(resp):
    text = resp.data.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def test_report_download_headers_and_columns(client, analysis):
    rid = analysis["analysis_id"]
    r = client.get(f"/api/analysis/{rid}/report.csv")
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("text/csv")
    assert r.headers["Content-Disposition"] == f'attachment; filename="reviewguard_report_{rid[:8]}.csv"'
    assert r.headers["Cache-Control"] == "no-store"
    rows = read_report(r)
    assert list(rows[0].keys()) == COLUMNS and len(rows) == len(ROWS)


def test_report_matches_stored_results(client, analysis):
    rid = analysis["analysis_id"]
    rows = read_report(client.get(f"/api/analysis/{rid}/report.csv"))
    api = client.get(f"/api/analysis/{rid}/reviews?per_page=100").get_json()["items"]
    for a, row in zip(api, rows):
        assert row["predicted_class"] == a["label_text"]
        assert row["rating"] == ("" if a["rating"] is None else str(int(a["rating"])))
        if a["probability_fake"] is None:
            assert row["probability_fake"] == "" and row["confidence"] == ""
        else:
            assert float(row["probability_fake"]) == pytest.approx(a["probability_fake"], abs=1e-4)
            assert 0 <= float(row["probability_fake"]) <= 1
    assert rows[-1]["predicted_class"] == "Not analysable"


def test_formula_injection_is_neutralised(client, analysis):
    rows = read_report(client.get(f"/api/analysis/{analysis['analysis_id']}/report.csv"))
    for row in rows:
        assert not row["original_review"].startswith(("=", "+", "-", "@"))
    assert rows[1]["original_review"].startswith("'=HYPERLINK")
    assert rows[2]["original_review"].startswith("'+1+1")
    assert rows[3]["original_review"].startswith("'@SUM") and "\n" in rows[3]["original_review"]   # commas/quotes/newlines survive


@pytest.mark.parametrize("value,expected", [
    ("=1+1", "'=1+1"), ("+1", "'+1"), ("-1", "'-1"), ("@x", "'@x"), ("\tcmd", "'\tcmd"), ("\rcmd", "'\rcmd"),
    ("  =1+1", "'  =1+1"), ("normal text", "normal text"), ("", ""), (None, ""), ("1 + 1 = 2", "1 + 1 = 2")])
def test_neutralise_cell(value, expected):
    assert neutralise_cell(value) == expected


def test_report_for_unknown_id_is_404(client):
    assert client.get("/api/analysis/" + "0" * 32 + "/report.csv").status_code == 404
    assert client.get("/api/analysis/../../etc/passwd/report.csv").status_code == 404


def test_report_button_present_on_pages(client, analysis):
    rid = analysis["analysis_id"]
    for page in (f"/dashboard/{rid}", f"/reviews/{rid}"):
        assert f"/api/analysis/{rid}/report.csv".encode() in client.get(page).data


def test_report_with_all_unanalysable(client):
    data = pd.DataFrame([["!!!", 5], ["???", 1]], columns=["text_", "rating"]).to_csv(index=False).encode()
    a = client.post("/api/analyze-csv", data={"file": (io.BytesIO(data), "x.csv")}, content_type="multipart/form-data").get_json()
    rows = read_report(client.get(f"/api/analysis/{a['analysis_id']}/report.csv"))
    assert [r["predicted_class"] for r in rows] == ["Not analysable"] * 2


# ------------------------------------------------------------------ secrets / errors
def test_env_file_is_loaded_and_never_served(tmp_path):
    (tmp_path / ".env").write_text("FLASK_DEBUG=1\n")
    code = ("import os; from dotenv import load_dotenv; "
            f"load_dotenv(r'{tmp_path / '.env'}', override=False); print(os.environ.get('FLASK_DEBUG'))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT,
                         env={k: v for k, v in os.environ.items() if k != "FLASK_DEBUG"}).stdout.strip()
    assert out == "1"
    c = create_app().test_client()
    for path in ("/.env", "/static/../.env", "/static/.env", "/config.py", "/static/../config.py"):
        assert c.get(path).status_code == 404


def test_env_example_has_no_secret_and_gitignore_hides_env():
    assert "KEY=" not in (ROOT / ".env.example").read_text().replace("# ", "")
    assert ".env" in (ROOT / ".gitignore").read_text().splitlines()


def test_unexpected_error_returns_generic_json_without_details(monkeypatch):
    import app as app_module

    def boom(*a, **k):
        raise RuntimeError("secret internal detail /home/user/path")
    monkeypatch.setattr(app_module, "analyse_reviews", boom)
    a = create_app()
    a.config["PROPAGATE_EXCEPTIONS"] = False
    data = pd.DataFrame([["fine text here", 5]], columns=["text_", "rating"]).to_csv(index=False).encode()
    r = a.test_client().post("/api/analyze-csv", data={"file": (io.BytesIO(data), "x.csv")}, content_type="multipart/form-data")
    assert r.status_code == 500 and r.get_json() == {"error": "Internal server error."}
    assert b"secret internal detail" not in r.data and b"Traceback" not in r.data
