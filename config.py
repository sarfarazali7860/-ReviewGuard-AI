"""Central settings for ReviewGuard AI.

Every setting lives here so you never have to hunt through the code.
Secrets (API keys) are NOT written here: they are read from environment
variables / a `.env` file in later stages.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Read secrets from a `.env` file next to this file (if python-dotenv is installed and the file exists).
# Real environment variables always win over the file. `.env` is listed in .gitignore: never share it.
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env", override=False)
except ImportError:
    pass

# --- Machine Learning model -------------------------------------------------
MODEL_PATH = Path(os.environ.get("MODEL_PATH", BASE_DIR / "models" / "fake_review_model.pkl"))

# What the loaded model was trained on. This is shown to the user so that
# results are never presented as more than they are.
MODEL_DOMAIN_NOTE = os.environ.get(
    "MODEL_DOMAIN_NOTE",
    "Trained on the Deceptive Opinion Spam Corpus (1,600 English hotel reviews).",
)

# --- Limits (protect the server from huge requests) -------------------------
MAX_REVIEWS_PER_REQUEST = 500          # reviews analysed in one request
MAX_REVIEW_CHARS = 5000                # longer reviews are rejected
MAX_CONTENT_LENGTH = 5 * 1024 * 1024   # 5 MB upper limit for any request body (also the CSV upload limit)
MAX_CSV_ROWS = 5000                    # a CSV with more rows is cut to its first 5000 (the user is told)

# --- Analysis results are kept in memory (no database), newest 20 for 1 hour ---
ANALYSIS_STORE_MAX_ITEMS = 20
ANALYSIS_STORE_TTL_SECONDS = 3600

# --- Flask ------------------------------------------------------------------
DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
