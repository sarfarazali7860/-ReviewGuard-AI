"""Text cleaning that MUST match the way the model was trained.

The saved model only understands text that was cleaned in exactly this way:
lowercase -> expand "n't" -> keep letters only -> split into words ->
remove stop-words (but keep no / not / nor / never) -> drop 1-letter words.

If you ever retrain the model, keep this file in sync with the training code,
otherwise the website will feed the model text it was never trained on.

Why is the NLTK stop-word list written out here instead of downloaded?
  * The list below is NLTK's standard English list (179 words). We checked that
    your model's vocabulary contains none of them, which confirms it was trained
    with this list.
  * No `nltk.download()` is needed, so the app starts the same way everywhere.
Why `.split()` instead of NLTK's word_tokenize?
  * After cleaning, the text contains only lowercase letters and spaces, where
    word_tokenize and split() give identical words.
"""
import re

_NLTK_ENGLISH_STOPWORDS = """
i me my myself we our ours ourselves you you're you've you'll you'd your yours yourself
yourselves he him his himself she she's her hers herself it it's its itself they them their
theirs themselves what which who whom this that that'll these those am is are was were be been
being have has had having do does did doing a an the and but if or because as until while of at
by for with about against between into through during before after above below to from up down
in out on off over under again further then once here there when where why how all any both each
few more most other some such no nor not only own same so than too very s t can will just don
don't should should've now d ll m o re ve y ain aren aren't couldn couldn't didn didn't doesn
doesn't hadn hadn't hasn hasn't haven haven't isn isn't ma mightn mightn't mustn mustn't needn
needn't shan shan't shouldn shouldn't wasn wasn't weren weren't won won't wouldn wouldn't
""".split()

# Negations change the meaning of a sentence, so they were kept during training.
_KEEP = {"no", "not", "nor", "never"}
STOP_WORDS = frozenset(_NLTK_ENGLISH_STOPWORDS) - _KEEP


def tokenize_clean(text: str) -> list:
    """Return the list of cleaned words for one review."""
    text = str(text).lower()
    text = re.sub(r"n't\b", " not", text)      # don't -> do not
    text = re.sub(r"[^a-z\s]", " ", text)       # keep letters only
    return [w for w in text.split() if len(w) > 1 and w not in STOP_WORDS]


def clean_text(text: str) -> str:
    """Return the cleaned review as one string (what the model receives)."""
    return " ".join(tokenize_clean(text))
