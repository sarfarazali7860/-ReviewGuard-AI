"""Stage 3 tests: pages, dashboard/review APIs, paging, filter, search, security headers.

Works with any saved model: it checks structure and arithmetic, not specific labels.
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

ROWS = [["Books_5", (i % 5) + 1, "OR",
         f"Review number {i}: I read this over a weekend and enjoyed the characters, ending felt rushed."]
        for i in range(25)]
ROWS.append(["Books_5", 5, "CG", "Zebra unique word. This product is great. I love this product."])
ROWS.append(["Books_5", 2, "OR", "!!! ???"])            # no usable words -> Not analysable


def csv_bytes():
    return pd.DataFrame(ROWS, columns=["category", "rating", "label", "text_"]).to_csv(index=False).encode()


@pytest.fixture()
def client():
    return create_app().test_client()


@pytest.fixture()
def analysis(client):
    r = client.post("/api/analyze-csv", data={"file": (io.BytesIO(csv_bytes()), "t.csv")},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    return r.get_json()


def test_pages_render(client):
    for path in ("/", "/about", "/dashboard", "/reviews"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert b"ReviewGuard" in r.data


def test_home_has_required_elements(client):
    html = client.get("/").data.decode()
    assert "Analyze Reviews" in html and "paste-text" in html and "csv-file" in html


def test_dashboard_and_reviews_pages_for_analysis(client, analysis):
    assert client.get(analysis["redirect_url"]).status_code == 200
    rid = analysis["analysis_id"]
    assert client.get(f"/reviews/{rid}").status_code == 200


def test_cookie_redirect_to_last_analysis(client, analysis):
    r = client.get("/dashboard")
    assert r.status_code == 302 and analysis["analysis_id"] in r.headers["Location"]


def test_unknown_or_bad_id_gives_404_page(client):
    assert client.get("/dashboard/" + "0" * 32).status_code == 404
    assert client.get("/dashboard/not-an-id").status_code == 404
    assert client.get("/api/analysis/" + "0" * 32).status_code == 404


def test_summary_api(client, analysis):
    s = client.get(f"/api/analysis/{analysis['analysis_id']}").get_json()["summary"]
    assert s["total_reviews_extracted"] == len(ROWS)
    assert s["skipped"] >= 1
    assert s["potentially_fake"] + s["likely_genuine"] == s["analysed"]
    assert s["file"]["rows"] == len(ROWS) and s["file"]["columns"] == 4


def test_reviews_paging_and_totals(client, analysis):
    base = f"/api/analysis/{analysis['analysis_id']}/reviews"
    d = client.get(base + "?per_page=10&page=1").get_json()
    assert d["total"] == len(ROWS) and d["pages"] == 3 and len(d["items"]) == 10
    d3 = client.get(base + "?per_page=10&page=99").get_json()
    assert d3["page"] == 3 and len(d3["items"]) == 7        # clamped to last page


def test_reviews_filters_partition_the_data(client, analysis):
    base = f"/api/analysis/{analysis['analysis_id']}/reviews?per_page=100&filter="
    counts = {k: client.get(base + k).get_json()["total"] for k in ("fake", "genuine", "skipped", "all")}
    assert counts["fake"] + counts["genuine"] + counts["skipped"] == counts["all"] == len(ROWS)
    skipped = client.get(base + "skipped").get_json()["items"]
    assert all(i["label_text"] == "Not analysable" and i["prediction"] is None for i in skipped)


def test_search_is_plain_text_not_regex(client, analysis):
    base = f"/api/analysis/{analysis['analysis_id']}/reviews?q="
    assert client.get(base + "zebra").get_json()["total"] == 1
    assert client.get(base + ".*").get_json()["total"] == 0        # would match all if it were a regex
    assert client.get(base + "(").get_json()["total"] == 0         # would crash a regex


def test_bad_query_parameters_return_400(client, analysis):
    base = f"/api/analysis/{analysis['analysis_id']}/reviews"
    for q in ("?filter=bogus", "?sentiment=bogus", "?per_page=0", "?per_page=1000", "?page=abc", "?q=" + "x" * 101):
        assert client.get(base + q).status_code == 400, q


def test_security_headers(client):
    r = client.get("/")
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get("/api/health").headers["Cache-Control"] == "no-store"


def test_no_inline_scripts_in_templates():
    for p in Path(config.__file__).parent.joinpath("templates").glob("*.html"):
        text = p.read_text(encoding="utf-8")
        assert "innerHTML" not in text
        for line in text.splitlines():
            if "<script" in line:
                assert "src=" in line, f"inline script in {p.name}"


def test_vendored_chart_served(client):
    r = client.get("/static/js/vendor/chart.umd.js")
    assert r.status_code == 200 and len(r.data) > 100_000


def test_html_escaping_of_review_text(client):
    rows = [["B", 5, "OR", "<script>alert(1)</script> I read this over a weekend and enjoyed it."]]
    data = pd.DataFrame(rows, columns=["category", "rating", "label", "text_"]).to_csv(index=False).encode()
    a = client.post("/api/analyze-csv", data={"file": (io.BytesIO(data), "x.csv")},
                    content_type="multipart/form-data").get_json()
    page = client.get(f"/reviews/{a['analysis_id']}").data.decode()
    assert "<script>alert(1)" not in page
