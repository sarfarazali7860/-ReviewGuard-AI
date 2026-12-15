"""Sentiment of a review's text: Positive, Negative or Neutral.

This is separate from the fake-review model. It answers "how does the review
sound?" (happy / unhappy), not "is it fake?".

We use VADER, a ready-made sentiment dictionary for English. It needs no
training and no downloads (`pip install vaderSentiment`). Its standard rule:
    score >=  0.05  -> Positive
    score <= -0.05  -> Negative
    otherwise       -> Neutral
Sentiment from text is an estimate: sarcasm and mixed reviews can be misjudged.
"""
POSITIVE, NEGATIVE, NEUTRAL = "Positive", "Negative", "Neutral"
_THRESHOLD = 0.05


class SentimentService:
    def __init__(self):
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            self._analyzer = SentimentIntensityAnalyzer()
        except Exception:                      # package missing or broken
            self._analyzer = None

    @property
    def available(self) -> bool:
        return self._analyzer is not None

    def classify(self, text: str):
        """Return (label, score) for one review; (None, None) if unavailable."""
        if self._analyzer is None:
            return None, None
        score = self._analyzer.polarity_scores(str(text))["compound"]
        if score >= _THRESHOLD:
            return POSITIVE, score
        if score <= -_THRESHOLD:
            return NEGATIVE, score
        return NEUTRAL, score

    def classify_many(self, texts) -> list:
        return [self.classify(t)[0] for t in texts]
