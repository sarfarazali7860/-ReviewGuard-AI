"""Print what is inside a saved model file WITHOUT running any code from it.

Usage:  python tools/inspect_model.py models/fake_review_model.pkl
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from services.model_service import ModelLoadError, ModelService  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else "models/fake_review_model.pkl"
try:
    info = ModelService(path, config.MODEL_DOMAIN_NOTE).info()
except ModelLoadError as exc:
    sys.exit(f"Problem: {exc}")

for key, value in info.items():
    print(f"{key}: {value}")
