"""Turns a CSV of reviews into predictions and dashboard statistics.

Pipeline (all in memory; nothing from the upload is ever written to disk):
    CSV bytes -> load_reviews_csv() -> pandas DataFrame
              -> analyse_reviews()  -> your trained model + sentiment + statistics

Everything is computed from the real data and the real model output. If a
number cannot be computed (for example no ratings in the file) it is `None`,
never a made-up value.
"""
import io
import threading
import time
import uuid
from collections import Counter, OrderedDict
from dataclasses import dataclass, field

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

import config
from services.text_preprocessing import tokenize_clean

# Column names we recognise (compared in lower case, so "Text_" or "REVIEW" also work).
TEXT_COLUMNS = ["text_", "text", "review_text", "review", "reviews", "review_body", "content", "comment", "body"]
RATING_COLUMNS = ["rating", "stars", "star_rating", "review_rating", "score", "overall"]
CATEGORY_COLUMNS = ["category", "product_category", "department"]


class ReviewFileError(Exception):
    """The uploaded file cannot be used. The message is safe to show to the user."""


@dataclass
class LoadedReviews:
    df: pd.DataFrame                  # columns: text, rating, category
    file_rows: int                    # rows in the uploaded file
    file_columns: int                 # columns in the uploaded file
    truncated: bool
    text_column: str
    rating_column: str = None
    category_column: str = None
    notes: list = field(default_factory=list)


def _find_column(lowered_to_original: dict, candidates):
    for name in candidates:
        if name in lowered_to_original:
            return lowered_to_original[name]
    return None


def load_reviews_csv(data: bytes, max_rows: int = None) -> LoadedReviews:
    """Read CSV bytes safely and return the reviews in a clean DataFrame."""
    max_rows = max_rows or config.MAX_CSV_ROWS
    if not data or not data.strip():
        raise ReviewFileError("The file is empty.")

    notes = []
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
        notes.append("The file was not UTF-8, so it was read as Latin-1; some special characters may look different.")

    try:
        raw = pd.read_csv(io.StringIO(text), dtype=str, on_bad_lines="skip")
    except (EmptyDataError, ParserError, ValueError):
        raise ReviewFileError("This does not look like a valid CSV file.")
    if raw.shape[1] == 0 or raw.empty:
        raise ReviewFileError("The CSV file has no review rows.")

    file_rows, file_columns = raw.shape
    lowered = {}
    for col in raw.columns:
        lowered.setdefault(str(col).strip().lower(), col)

    text_col = _find_column(lowered, TEXT_COLUMNS)
    if text_col is None:
        raise ReviewFileError(
            "Could not find the review text column. Rename it to one of: "
            + ", ".join(TEXT_COLUMNS[:5]) + ". Columns found in your file: "
            + ", ".join(str(c) for c in raw.columns[:15]) + "."
        )
    rating_col = _find_column(lowered, RATING_COLUMNS)
    category_col = _find_column(lowered, CATEGORY_COLUMNS)

    truncated = len(raw) > max_rows
    if truncated:
        raw = raw.head(max_rows)
        notes.append(f"The file has {file_rows} rows; only the first {max_rows} were analysed.")

    reviews = pd.DataFrame({"text": raw[text_col].fillna("").astype(str).str.strip()})
    if rating_col is not None:
        rating = pd.to_numeric(raw[rating_col], errors="coerce")
        reviews["rating"] = rating.where(rating.between(1, 5))      # only ratings 1 to 5 are valid
    else:
        reviews["rating"] = float("nan")
        notes.append("No rating column found, so rating statistics are not available.")
    if category_col is not None:
        reviews["category"] = raw[category_col].fillna("").astype(str).str.strip().replace("", pd.NA)
    else:
        reviews["category"] = pd.NA

    return LoadedReviews(reviews.reset_index(drop=True), file_rows, file_columns, truncated,
                         str(text_col), None if rating_col is None else str(rating_col),
                         None if category_col is None else str(category_col), notes)


def load_reviews_text(raw, max_rows: int = None) -> LoadedReviews:
    """Reviews pasted into the website: one review per line. Empty lines are ignored."""
    max_rows = max_rows or config.MAX_CSV_ROWS
    if not isinstance(raw, str) or not raw.strip():
        raise ReviewFileError("Paste at least one review (one review per line).")
    lines = [ln.strip() for ln in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    lines = [ln for ln in lines if ln]
    if not lines:
        raise ReviewFileError("Paste at least one review (one review per line).")
    notes = ["Pasted reviews have no rating or category, so rating and category statistics are not available."]
    total = len(lines)
    if total > max_rows:
        lines = lines[:max_rows]
        notes.append(f"You pasted {total} lines; only the first {max_rows} were analysed.")
    df = pd.DataFrame({"text": lines, "rating": float("nan"), "category": pd.NA})
    return LoadedReviews(df, total, 1, total > max_rows, "text", None, None, notes)


def _pct(part: int, whole: int):
    """Percentage, or None when there is nothing to divide by (never divides by zero)."""
    return round(part / whole * 100, 2) if whole else None


LENGTH_BUCKETS = [("1-10", 1, 10), ("11-25", 11, 25), ("26-50", 26, 50), ("51-100", 51, 100), ("100+", 101, 10 ** 9)]


def length_distribution(done):
    """How many analysed reviews fall in each word-count bucket, split by predicted class."""
    words = done["text"].str.split().str.len()
    out = {"buckets": [b[0] for b in LENGTH_BUCKETS], "fake": [], "genuine": []}
    for _, lo, hi in LENGTH_BUCKETS:
        in_bucket = (words >= lo) & (words <= hi)
        out["fake"].append(int((in_bucket & (done["prediction"] == "Fake")).sum()))
        out["genuine"].append(int((in_bucket & (done["prediction"] == "Genuine")).sum()))
    return out


def top_words(done, per_class=10):
    """Words that appear in the most reviews of each predicted class (a review counts a word once).

    These are the most COMMON words, not proof of why the model decided; common words appear in both classes."""
    out = {}
    for key, label in (("fake", "Fake"), ("genuine", "Genuine")):
        counter = Counter()
        for text in done.loc[done["prediction"] == label, "text"]:
            counter.update(set(tokenize_clean(text)))
        out[key] = [[w, n] for w, n in counter.most_common(per_class)]
    return out


def analyse_reviews(loaded: LoadedReviews, model, sentiment) -> dict:
    """Run the trained model on every review and build the statistics.

    Returns {"df": DataFrame of results, "summary": dict}.
    """
    df = loaded.df.copy()
    notes = list(loaded.notes)

    # very long reviews are cut to the limit before analysis
    too_long = int((df["text"].str.len() > config.MAX_REVIEW_CHARS).sum())
    if too_long:
        notes.append(f"{too_long} review(s) were longer than {config.MAX_REVIEW_CHARS} characters; only the first "
                     f"{config.MAX_REVIEW_CHARS} characters were analysed.")
    texts = df["text"].str.slice(0, config.MAX_REVIEW_CHARS).tolist()

    # --- the real model ---
    results = model.predict_texts(texts)
    df["label_text"] = [r["label_text"] for r in results]
    df["prediction"] = [r["prediction"] for r in results]
    df["probability_fake"] = [r["probability_fake"] for r in results]
    df["confidence"] = [r["confidence"] for r in results]

    analysed_mask = df["prediction"].notna()
    analysed = int(analysed_mask.sum())
    skipped = len(df) - analysed
    if skipped:
        notes.append(f"{skipped} review(s) had no usable words (empty or only symbols) and were not analysed.")

    # --- sentiment (only for analysed reviews) ---
    df["sentiment"] = None
    if sentiment.available:
        df.loc[analysed_mask, "sentiment"] = sentiment.classify_many(df.loc[analysed_mask, "text"])
    else:
        notes.append("Sentiment analysis is not available (install it with: pip install vaderSentiment).")

    fake = int((df["prediction"] == "Fake").sum())
    genuine = int((df["prediction"] == "Genuine").sum())
    done = df[analysed_mask]

    # --- rating statistics (analysed reviews with a valid 1-5 rating) ---
    rated = done["rating"].dropna()
    rating_distribution = {str(i): int((rated.round() == i).sum()) for i in range(1, 6)}

    # --- category ---
    category_distribution = done["category"].dropna().value_counts().head(10).to_dict()
    n_categories = int(done["category"].nunique())
    if n_categories == 0:
        category = None
    elif n_categories == 1:
        category = next(iter(category_distribution))
    else:
        category = f"{n_categories} categories"

    summary = {
        "file": {
            "rows": loaded.file_rows, "columns": loaded.file_columns,
            "truncated": loaded.truncated, "text_column": loaded.text_column,
            "rating_column": loaded.rating_column, "category_column": loaded.category_column,
        },
        "total_reviews_extracted": len(df),
        "analysed": analysed,
        "skipped": skipped,
        "potentially_fake": fake,
        "fake_percentage": _pct(fake, analysed),
        "likely_genuine": genuine,
        "genuine_percentage": _pct(genuine, analysed),
        "average_rating": round(float(rated.mean()), 2) if len(rated) else None,
        "rated_reviews": int(len(rated)),
        "rating_distribution": rating_distribution,
        "sentiment": {
            "available": sentiment.available,
            "positive": int((df["sentiment"] == "Positive").sum()),
            "negative": int((df["sentiment"] == "Negative").sum()),
            "neutral": int((df["sentiment"] == "Neutral").sum()),
        },
        "category": category,
        "category_distribution": category_distribution,
        "length_distribution": length_distribution(done),
        "top_words": top_words(done),
        "messages": notes + ([] if analysed else ["No review could be analysed, so no percentages are shown."]),
    }
    return {"df": df, "summary": summary}


class AnalysisStore:
    """Keeps recent analyses in memory so later pages can read them.

    No database: it holds the newest `max_items` for `ttl_seconds`. It is lost when
    the server restarts, which is fine for this project.
    """

    def __init__(self, max_items=None, ttl_seconds=None):
        self.max_items = max_items or config.ANALYSIS_STORE_MAX_ITEMS
        self.ttl = ttl_seconds or config.ANALYSIS_STORE_TTL_SECONDS
        self._items = OrderedDict()
        self._lock = threading.Lock()

    def _purge(self):
        now = time.time()
        for key in [k for k, v in self._items.items() if now - v["time"] > self.ttl]:
            del self._items[key]
        while len(self._items) > self.max_items:
            self._items.popitem(last=False)

    def put(self, df, summary) -> str:
        analysis_id = uuid.uuid4().hex
        with self._lock:
            self._items[analysis_id] = {"df": df, "summary": summary, "time": time.time()}
            self._purge()
        return analysis_id

    def get(self, analysis_id):
        with self._lock:
            self._purge()
            return self._items.get(analysis_id)
