"""Make a small sample CSV from your big dataset so you can try the website's upload.

Usage:   python tools/make_sample_csv.py "fake reviews dataset.csv" 300
Creates: sample_reviews.csv   (random rows; the answer column `label` is removed)

IMPORTANT: your model was trained on about 80% of these rows, so the website will
look very accurate on this sample. That is NOT a measure of real accuracy; the
honest accuracy is the held-out test score from the training notebook.
"""
import sys

import pandas as pd

if len(sys.argv) < 2:
    sys.exit('Usage: python tools/make_sample_csv.py "fake reviews dataset.csv" [rows]')

source = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 300
df = pd.read_csv(source)
sample = df.sample(n=min(n, len(df)), random_state=7).drop(columns=["label"], errors="ignore")
sample.to_csv("sample_reviews.csv", index=False)
print(f"Wrote sample_reviews.csv with {len(sample)} rows and columns {list(sample.columns)}")
