"""English gate, model-card preprocessing, and local batched inference."""
import os
import re
import threading
import time
import unicodedata

from .domain import LABELS, Prediction

MODEL_ID = "cardiffnlp/twitter-roberta-base-sentiment-latest"
# A conservative aid, not a complete mixed-language detector.
ROMANIZED = set("hai hain nahi nahin bahut accha acha achha bakwas kya kyun kaise mera mujhe tum yaar bhai anna chennagide illa ide guru mast swalpa namm nimma nodi kannada hindi namaste".split())


def preprocess(text):
    return " ".join("@user" if t.startswith("@") and len(t) > 1 else
                    "http" if t.startswith("http") else t for t in text.split(" "))


def language_gate(text):
    from langdetect import DetectorFactory, detect_langs, LangDetectException
    DetectorFactory.seed = 0
    content = re.sub(r"https?://\S+|@\w+", " ", text)
    if any(c.isalpha() and "LATIN" not in unicodedata.name(c, "") for c in content):
        return False, "non-English/mixed", "Non-Latin script; English-only model"
    words = re.findall(r"[a-zA-Z]+", content.lower())
    if set(words) & ROMANIZED:
        return False, "mixed/romanized", "Possible Hindi/Kannada or mixed-language text"
    if len(words) < 3:
        return False, "undetermined", "Too little language evidence (fewer than three words)"
    try:
        languages = detect_langs(content)
        top = languages[0]
        supported = top.lang == "en" and top.prob >= .90
        return supported, top.lang, "" if supported else "English detection below policy threshold"
    except LangDetectException:
        return False, "undetermined", "Language detection failed"


def labels_from_config(mapping):
    labels = {int(k): str(v).lower() for k, v in mapping.items()}
    if set(labels) != {0, 1, 2} or set(labels.values()) != set(LABELS):
        raise ValueError("Unexpected model label mapping; refusing to guess")
    return labels


def from_scores(scores, threshold, **kwargs):
    if set(scores) != set(LABELS):
        raise ValueError("All three class scores are required")
    label = max(scores, key=scores.get)
    return Prediction("classified" if scores[label] >= threshold else "uncertain",
                      label, scores, **kwargs)


class TransformerAnalyzer:
    def __init__(self, threshold=.60, revision="main", local_only=False):
        if not 0 <= threshold <= 1:
            raise ValueError("Threshold must be between zero and one")
        self.threshold, self.requested_revision, self.local_only = threshold, revision, local_only
        self.model = None
        self.lock = threading.Lock()
        self.model_id, self.revision = MODEL_ID, "not loaded"

    def load(self):
        with self.lock:
            if self.model is not None:
                return
            import torch
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            options = dict(revision=self.requested_revision, local_files_only=self.local_only,
                           trust_remote_code=False)
            self.tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, **options)
            model = AutoModelForSequenceClassification.from_pretrained(MODEL_ID, **options)
            self.mapping = labels_from_config(model.config.id2label)
            resolved = getattr(model.config, "_commit_hash", None)
            if not resolved:
                raise RuntimeError("Cannot resolve model commit; reproducible inference requires a revision")
            self.revision = resolved
            torch.set_num_threads(min(4, os.cpu_count() or 1))
            self.model = model.eval()  # CPU is the portable default; weights never leave this process.

    def analyze(self, messages):
        output, eligible = {}, []
        for msg in messages:
            normalized = preprocess(msg.text)
            if msg.kind != "textMessageEvent" or not msg.text.strip():
                output[msg.id] = Prediction("non_text", normalized=normalized, reason="Empty or non-text event")
                continue
            ok, language, reason = language_gate(msg.text)
            if not ok:
                output[msg.id] = Prediction("unsupported", normalized=normalized,
                                            language=language, reason=reason)
            else:
                eligible.append((msg, normalized, language))
        if eligible:
            self.load()
            import torch
            start = time.perf_counter()
            inputs = self.tokenizer([x[1] for x in eligible], padding=True, truncation=True,
                                    max_length=512, return_tensors="pt")
            with torch.inference_mode():
                scores = self.model(**inputs).logits.softmax(dim=-1).cpu().tolist()
            elapsed = (time.perf_counter() - start) * 1000 / len(eligible)
            for (msg, normalized, language), row in zip(eligible, scores):
                output[msg.id] = from_scores(dict(zip((self.mapping[i] for i in range(3)), row)),
                    self.threshold, normalized=normalized, language=language, model_id=self.model_id,
                    revision=self.revision, inference_ms=elapsed)
        return output


class FixtureAnalyzer:
    """Explicit recorded/handwritten scores: never represented as transformer inference."""
    model_id = "synthetic-fixture"
    revision = "fixture-v1"

    def analyze(self, messages):
        output = {}
        for msg in messages:
            values = dict(msg.fixture or {})
            if not values:
                output[msg.id] = Prediction("failed", reason="No saved prediction available")
            else:
                output[msg.id] = Prediction(**{k: v for k, v in values.items()
                                              if k in Prediction.__dataclass_fields__})
        return output
