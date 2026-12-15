"""Loads the trained model and turns review texts into predictions.

This file does NOT train anything. It only loads the model you already saved
(`models/fake_review_model.pkl`) and uses it.

Safe loading
------------
A .pkl file can contain code that runs the moment it is loaded, so we never use
a plain `joblib.load()` on it. `load_bundle()` uses an allow-list: only
scikit-learn, NumPy, SciPy and joblib classes may be created. Anything else
raises an error and nothing runs.
"""
import warnings
from pathlib import Path

from joblib.numpy_pickle import NumpyUnpickler

from services.text_preprocessing import clean_text

_ALLOWED_PREFIXES = ("sklearn.", "numpy", "scipy.", "joblib.", "collections")

REQUIRED_KEYS = ("pipeline", "best_model_name", "label_map")

# Text shown to users (predictions are never "verified facts").
LABEL_GENUINE = "Likely Genuine"
LABEL_FAKE = "Potentially Fake"
LABEL_SKIPPED = "Not analysable"


class ModelLoadError(Exception):
    """Raised when the model file is missing, unsafe or not in the expected format."""


class _SafeUnpickler(NumpyUnpickler):
    def find_class(self, module, name):
        if not module.startswith(_ALLOWED_PREFIXES):
            raise ModelLoadError(f"Blocked unsafe object in model file: {module}.{name}")
        return super().find_class(module, name)


def load_bundle(path) -> dict:
    """Load the saved dictionary (pipeline + metadata) with the safe allow-list."""
    path = Path(path)
    if not path.is_file():
        raise ModelLoadError(
            f"Model file not found: {path}\n"
            "Put your trained file at models/fake_review_model.pkl (or set MODEL_PATH)."
        )
    caught = []
    try:
        with open(path, "rb") as f, warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            bundle = _SafeUnpickler(f.name, f, ensure_native_byte_order=True).load()
            caught = [str(x.message) for x in w]
    except ModelLoadError:
        raise
    except Exception as exc:  # corrupted file, wrong library version, ...
        raise ModelLoadError(f"Could not read the model file ({type(exc).__name__}: {exc}).") from exc

    if not isinstance(bundle, dict) or any(k not in bundle for k in REQUIRED_KEYS):
        raise ModelLoadError(
            "The model file is not in the expected format. It must be a dictionary with the keys "
            f"{list(REQUIRED_KEYS)} (this is what the training notebook saves)."
        )
    pipe = bundle["pipeline"]
    if not (hasattr(pipe, "predict") and hasattr(pipe, "named_steps")):
        raise ModelLoadError("bundle['pipeline'] is not a scikit-learn Pipeline.")
    bundle["_load_warnings"] = caught
    return bundle


class ModelService:
    """Holds the loaded model and answers prediction requests."""

    def __init__(self, model_path, domain_note=""):
        self.model_path = Path(model_path)
        self.domain_note = domain_note
        self.bundle = load_bundle(self.model_path)
        self.pipeline = self.bundle["pipeline"]
        self.label_map = {int(k): str(v) for k, v in self.bundle["label_map"].items()}

        classifier = self.pipeline.steps[-1][1]
        self.classes = [int(c) for c in classifier.classes_]
        self.supports_probability = hasattr(self.pipeline, "predict_proba")

        # Which class number means "fake"? Read it from the saved label map.
        fake = [k for k, v in self.label_map.items() if any(t in v.lower() for t in ("fake", "deceptive"))]
        genuine = [k for k, v in self.label_map.items() if any(t in v.lower() for t in ("genuine", "truthful", "original"))]
        if len(fake) != 1 or len(genuine) != 1:
            raise ModelLoadError(f"Cannot tell fake from genuine in label_map: {self.label_map}")
        self.fake_class, self.genuine_class = fake[0], genuine[0]
        if self.supports_probability:
            self._fake_col = self.classes.index(self.fake_class)

    # ------------------------------------------------------------------ info
    def info(self) -> dict:
        """Facts about the loaded model, safe to show on the website."""
        vectorizer = self.pipeline.steps[0][1]
        vocab = getattr(vectorizer, "vocabulary_", None)
        return {
            "model_name": self.bundle["best_model_name"],
            "pipeline_steps": [type(step).__name__ for _, step in self.pipeline.steps],
            "supports_probability": self.supports_probability,
            "vocabulary_size": len(vocab) if vocab is not None else None,
            "label_map": self.label_map,
            "trained_on": self.bundle.get("trained_on") or self.domain_note,
            "metrics_from_training_notebook": self.bundle.get("metrics"),
            "load_warnings": self.bundle.get("_load_warnings", []),
            "note": "Metrics were measured on the model's own held-out test data. They do not describe "
                    "accuracy on other websites or product types.",
        }

    # --------------------------------------------------------------- predict
    def predict_texts(self, texts) -> list:
        """Classify a list of review texts. Returns one dictionary per review.

        Reviews that contain no usable words after cleaning cannot be analysed;
        they are returned as 'Not analysable' instead of being guessed.
        """
        texts = ["" if t is None else str(t) for t in texts]
        cleaned = [clean_text(t) for t in texts]
        usable = [i for i, c in enumerate(cleaned) if c]

        results = [
            {"index": i, "prediction": None, "label_text": LABEL_SKIPPED,
             "probability_fake": None, "confidence": None}
            for i in range(len(texts))
        ]
        if not usable:
            return results

        batch = [cleaned[i] for i in usable]
        predicted = self.pipeline.predict(batch)
        proba = self.pipeline.predict_proba(batch) if self.supports_probability else None

        for row, i in enumerate(usable):
            is_fake = int(predicted[row]) == self.fake_class
            item = results[i]
            item["prediction"] = "Fake" if is_fake else "Genuine"
            item["label_text"] = LABEL_FAKE if is_fake else LABEL_GENUINE
            if proba is not None:
                p_fake = float(proba[row, self._fake_col])
                item["probability_fake"] = round(p_fake, 4)
                # confidence = probability of the class that was predicted
                item["confidence"] = round(p_fake if is_fake else 1.0 - p_fake, 4)
        return results
