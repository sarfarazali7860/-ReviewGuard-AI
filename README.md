# ReviewGuard AI – Intelligent Fake Review Detection System

A Flask website that classifies customer reviews as **Likely Genuine** or **Potentially Fake** with a trained
Machine Learning model, and shows the results on a dashboard with charts, a searchable review table and a
downloadable CSV report.

> **Read this first (honest limits)**
> * The model is an SVM (Linear) trained on the *Fake Reviews Dataset*: **CG** = computer-generated (treated as Fake), **OR** = original (Genuine); 40,378 unique reviews after cleaning, 10 Amazon-style categories.
>   Measured on its own held-out test set: accuracy 0.919, precision 0.922, recall 0.916, F1 0.919. Holding each category out in turn gave 0.81 to 0.92 accuracy (average 0.878).
> * These numbers describe **this dataset only**. "Potentially Fake" mostly means "reads like computer-generated text". It is a pattern estimate, **never proof** that a review or a person is fake.
> * The website does **not** fetch reviews from product links (shops offer no suitable official review API and scraping breaks their terms; see section 7). Reviews come from a **CSV upload** or from **pasted text**.

---

## 1. Install and run (Windows + VS Code)

1. Install **Python 3.10+** and **VS Code** (with the *Python* extension).
2. VS Code: **File, Open Folder…**, choose the `ReviewGuard-AI` folder.
3. **Terminal, New Terminal**, then:

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q               # expect: 122 passed
python app.py
```

4. Open **http://127.0.0.1:5000** and keep the terminal open (closing it stops the website).

Windows tips
* "running scripts is disabled": run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again.
* "No space left on device": free disk space (pip needs a few hundred MB).
* Old page still showing after an update: another server is still running. `netstat -ano | findstr :5000`, then `taskkill /PID <the number> /F` (write the real number), restart `python app.py`, press `Ctrl + F5` in the browser.
* One test may show as *skipped* only if `vaderSentiment` is missing; `pip install vaderSentiment`.

## 2. How to use it

1. **Home**: choose a CSV (drag and drop works) and press **Analyze Reviews**. The CSV needs a review-text column named `text_`, `text`, `review`, `review_text`, `reviews`, `review_body`, `content`, `comment` or `body`. Optional: `rating` (1 to 5) and `category`. Limits: 5 MB, 5,000 rows.
2. **Dashboard**: reviews extracted, total rows and columns in the file, Potentially Fake and Likely Genuine counts and percentages, average rating, positive/negative/neutral sentiment, product category, and six charts (fake vs genuine, rating distribution, sentiment, category, review length by class, most common words per class). The word chart shows how many reviews contain each word; common words appear in both classes, so it does not explain the model's decisions.
3. **Review details**: every review with rating, prediction, confidence and sentiment; search, filter (Fake / Genuine / Not analysable, sentiment), paging.
4. **Download PDF summary** (Dashboard): numbers and simple bar charts only, no review text.
4b. **Download CSV report**: original review, rating, category, predicted class, `probability_fake`, `confidence`, sentiment.
5. **Check one review tab**: type one review and see the model's answer at once (probability of fake, confidence, sentiment). Nothing is stored.
5b. **Paste reviews tab**: paste reviews copied from any product page, one review per line (blank lines are ignored). **Try sample reviews** fills the box with 12 demo reviews written for testing (not real customer reviews). Pasted reviews have no rating or category, so those cards show "—"/"Not provided".
6. **Compare** (sidebar): put two of your recent analyses (kept 1 hour, this browser only) side by side.
7. Light/dark mode button at the bottom of the sidebar (mobile: top-right).

Make a test file from the training data: `python tools/make_sample_csv.py` (needs the dataset file; see the script). Because it samples the *training* data, accuracy on it looks better than it would on new reviews.

## 3. Project structure

| Path | Purpose |
|---|---|
| `app.py` | Flask app: pages, JSON APIs, security headers, error handling |
| `config.py` | All settings; loads `.env`; limits |
| `models/fake_review_model.pkl` | Your trained model (Pipeline TF-IDF → calibrated SVM + metadata) |
| `services/model_service.py` | Safe model loading (allow-list unpickler) and predictions |
| `services/text_preprocessing.py` | `clean_text()`; identical to the cleaning used in training |
| `services/analysis_service.py` | CSV reading, statistics, in-memory result store |
| `services/sentiment_service.py` | VADER sentiment (separate from the fake-review model) |
| `services/report_service.py` | CSV report with formula-injection protection |
| `services/pdf_report.py` | PDF summary (reportlab) |
| `templates/`, `static/` | Pages, CSS (light/dark), JS, vendored Chart.js 4.6.1 (MIT) |
| `tests/` | 122 automatic tests (no internet needed) |
| `tools/` | `inspect_model.py` (look inside a .pkl safely), `make_sample_csv.py` |
| `.env.example` | Template for secrets; copy to `.env` |

## 4. How it works

```
CSV -> pandas DataFrame -> clean_text() -> TF-IDF (1-2 word n-grams) -> calibrated SVM -> label + probability
                                      \-> VADER sentiment (rating/sentiment/category stats)  -> dashboard JSON -> Chart.js
```
* The model is loaded **once** at start-up and never trained by the website.
* Every number on the dashboard is computed from real model output. Nothing is hard-coded or random. If nothing can be analysed, percentages are shown as "—" (no division by zero).
* `confidence` = the SVM's probability for the predicted class (Platt scaling). It is an estimate, not a guarantee.
* Reviews with no usable words are shown as **Not analysable** instead of being guessed.
* Results are kept in memory for 1 hour (max 20) and then discarded. No database; uploaded files are never saved.

## 5. Security measures

* **Safe model loading:** a `.pkl` can run code; only scikit-learn / NumPy / SciPy / joblib objects are allowed (tested with a malicious file).
* **Uploads:** 5 MB limit, `.csv` only, read in memory, row/length limits, plain-text search (no regex).
* **XSS:** the browser inserts text with `textContent` only; Content-Security-Policy `script-src 'self'` (no inline scripts); `X-Frame-Options: DENY`, `nosniff`, no referrer.
* **No outgoing requests:** the server never downloads anything from the internet, so there is no SSRF risk.
* **Settings file:** optional `.env` (ignored by git, never served by the web server). No API keys are used.
* **CSV injection:** report cells starting with `= + - @` (or tab/CR) get a leading `'`, so a review starting with "-" or "+" shows an apostrophe in the report.
* **Errors:** unexpected failures show a generic message; details only in the terminal log.
* Not included: user accounts, rate limiting, HTTPS. This is a local learning/demo app; add those (and a production server such as gunicorn/waitress) before exposing it publicly.

## 6. Tests

`python -m pytest -q` runs 122 tests covering model loading (including a malicious pickle), preprocessing, CSV parsing, statistics, zero-review handling, sentiment, all pages and APIs, paging/filter/search, security headers, pasted reviews, report content, formula injection, `.env` handling and error responses. Tests check structure and arithmetic and work with any saved model. They do **not** measure model accuracy; that was measured in the training notebook.

## 7. Why there is no "paste a product link" feature

An earlier version accepted product links. It was removed on purpose:
* Amazon's official APIs do not return customer review text (Amazon API discussion, 2022 to 2024) and its Conditions of Use restrict automated collection.
* No public Daraz API for customer review text was found (its open platform is for sellers).
* The eBay APIs that were checked (Browse, Feedback) do not return product reviews (a quick check, not a full audit).
* Small online stores usually get reviews from separate review apps that only the store owner can export.
* Reading review text out of shop pages (scraping) breaks these sites' terms and runs into CAPTCHAs, which this project does not bypass.

So reviews come from **CSV upload** (your own export or a dataset) or **pasted text** that you copied yourself.

## 8. Retraining or replacing the model

Run `ReviewGuard_train_CG_OR.ipynb` (Colab or VS Code), copy the new `fake_review_model.pkl` into `models/` (replace, do not keep a "copy"), then `python tools/inspect_model.py` to confirm. Keep `services/text_preprocessing.py` identical to the cleaning function in the notebook, and keep `scikit-learn==1.9.1` unless you retrain with another version.

## 9. Known limitations

* Trained on computer-generated vs original reviews of 10 product categories; real-world fake reviews written by humans are a different problem and will be harder.
* Accuracy is lower on unseen categories (about 4 points lower than on the test set).
* The prediction only sees the review text, not the reviewer, time, or purchase history.
* Sentiment (VADER) is a simple English word-based method.
* In-memory results disappear when the server restarts.

## 10. API reference (JSON)

| Method and path | Purpose |
|---|---|
| `GET /api/health`, `GET /api/model-info` | Status and model details |
| `POST /api/analyze-csv` (form field `file`) | Analyse a CSV; returns `analysis_id`, summary, preview |
| `POST /api/analyze-paste` (`{"text": "one review per line"}`) | Analyse pasted reviews |
| `GET /api/analysis/<id>` | Summary statistics |
| `GET /api/analysis/<id>/reviews?page&per_page&filter&sentiment&q` | Review table data |
| `GET /api/analysis/<id>/report.csv` | CSV report download |
| `POST /api/check-review` (`{"text": "..."}`) | Check one review; nothing stored |
| `GET /api/analyses` | This browser's recent analyses (from its cookie) for Compare |
| `GET /api/analysis/<id>/report.pdf` | PDF summary download |
| `POST /api/analyze-text` | Developer endpoint: `{"texts": [...]}` |

## 11. Build history

Stage 1 Flask + model + preprocessing, Stage 2 CSV + statistics + sentiment, Stage 3 dashboard/pages/dark mode, Stages 4 and 5 added URL checking and review-source adapters; they were later removed (section 7) and replaced by pasted reviews. Stage 6 report + `.env` + errors, Stage 7 final testing and documentation.
