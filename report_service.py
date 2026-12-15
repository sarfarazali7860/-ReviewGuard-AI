"""Stage 6: build the downloadable CSV report from the real analysis results.

CSV formula injection: if a review starts with = + - @ (or a tab / carriage return), Excel and
Google Sheets may run it as a formula when the file is opened. Attackers can hide such text in
reviews. So every TEXT cell that could be read as a formula gets a leading apostrophe (') which
makes spreadsheets treat it as plain text. Numbers are written as numbers and are not changed.
"""
import csv
import io

import pandas as pd

COLUMNS = ["row", "original_review", "rating", "category", "predicted_class",
           "probability_fake", "confidence", "sentiment"]
_DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r")


def neutralise_cell(value):
    """Return text that a spreadsheet will never run as a formula."""
    text = "" if value is None else str(value)
    if text.startswith(_DANGEROUS_START) or text.lstrip().startswith(_DANGEROUS_START):
        return "'" + text
    return text


def _number(value, digits):
    if value is None or pd.isna(value):
        return ""
    return round(float(value), digits)


def build_report_csv(df):
    """Return the report as UTF-8 bytes (with a BOM so Excel shows special characters correctly)."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(COLUMNS)
    for idx, row in df.iterrows():
        rating = row["rating"]
        writer.writerow([
            int(idx) + 1,
            neutralise_cell(row["text"]),
            "" if pd.isna(rating) else (int(rating) if float(rating).is_integer() else round(float(rating), 2)),
            "" if pd.isna(row["category"]) else neutralise_cell(row["category"]),
            row["label_text"],                                   # Likely Genuine / Potentially Fake / Not analysable
            _number(row["probability_fake"], 4),                 # model's probability that it is fake (0 to 1)
            _number(row["confidence"], 4),                       # probability of the predicted class
            "" if pd.isna(row["sentiment"]) else row["sentiment"],
        ])
    return ("﻿" + out.getvalue()).encode("utf-8")
