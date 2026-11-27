from datetime import timedelta

import pytest

from vibelens.aggregation import overview, timeline, comparison
from vibelens.domain import Message, utcnow, stamp
from vibelens.sentiment import (labels_from_config, preprocess, from_scores,
                               TransformerAnalyzer, language_gate)
from vibelens.evaluation import evaluate


def row(at, status="classified", label="positive"):
    return {"published_at": stamp(at), "status": status, "label": label}


def test_model_card_preprocessing_and_label_mapping():
    assert preprocess("@alice I am NOT happy 😢!!! https://example.org") == "@user I am NOT happy 😢!!! http"
    assert labels_from_config({"0": "negative", "1": "neutral", "2": "positive"})[2] == "positive"
    with pytest.raises(ValueError):
        labels_from_config({0: "LABEL_0", 1: "LABEL_1", 2: "LABEL_2"})
    assert from_scores({"negative": .2, "neutral": .45, "positive": .35}, .6).status == "uncertain"


def test_language_and_nontext_are_not_neutral():
    analyzer = TransformerAnalyzer()
    messages = [Message("empty", "", stamp()), Message("event", "Joined channel", stamp(), "newSponsorEvent"),
                Message("hi", "मुझे यह पसंद है", stamp()), Message("kn", "ಇದು ಚೆನ್ನಾಗಿದೆ", stamp()),
                Message("mixed", "This performance bahut accha hai", stamp()), Message("short", "great", stamp())]
    result = analyzer.analyze(messages)
    assert result["empty"].status == result["event"].status == "non_text"
    assert all(result[k].status == "unsupported" for k in ("hi", "kn", "mixed", "short"))
    assert analyzer.model is None
    assert language_gate("I really love this amazing performance!")[0]


def test_window_boundaries_and_denominator():
    now = utcnow()
    rows = [row(now - timedelta(seconds=60)), row(now - timedelta(seconds=1), label="negative"),
            row(now), row(now - timedelta(seconds=30), "uncertain", "neutral"),
            row(now - timedelta(seconds=20), "unsupported", None)]
    result = overview(rows, now - timedelta(seconds=60), now)
    assert result["eligible"] == 2
    assert result["percentages"] == {"negative": 50, "neutral": 0, "positive": 50}
    assert result["excluded"]["uncertain"] == result["excluded"]["unsupported"] == 1


def test_empty_windows_and_timeline_gaps():
    now = utcnow().replace(second=0, microsecond=0)
    result = overview([])
    assert all(value is None for value in result["percentages"].values())
    frame = timeline([row(now), row(now + timedelta(minutes=2))], now, now + timedelta(minutes=2))
    assert frame["count"].tolist() == [1, 0, 1]
    assert frame.loc[1, "positive"] != frame.loc[1, "positive"]  # NaN, not zero.


def test_announcement_collecting_insufficient_and_ready():
    at = utcnow()
    rows = [row(at - timedelta(seconds=1)) for _ in range(5)] + [row(at) for _ in range(5)]
    assert comparison(rows, at, 60, at + timedelta(seconds=59))["state"] == "collecting data"
    assert comparison(rows[:2], at, 60, at + timedelta(seconds=60))["state"] == "insufficient data"
    result = comparison(rows, at, 60, at + timedelta(seconds=60))
    assert result["state"] == "ready" and result["before"]["eligible"] == result["after"]["eligible"] == 5
    assert comparison(rows, at, 60, at, ended=True)["state"] == "after-window incomplete"
    rows.append(row(at + timedelta(seconds=1), "pending", None))
    assert comparison(rows, at, 60, at + timedelta(seconds=60))["state"] == "collecting data"


def test_evaluation_excludes_abstentions_and_dev():
    rows = [{"status": "classified", "label": "positive", "reference_label": "positive", "reference_split": "test"},
            {"status": "uncertain", "label": "negative", "reference_label": "negative", "reference_split": "test"},
            {"status": "unsupported", "label": None, "reference_label": "neutral", "reference_split": "test"},
            {"status": "classified", "label": "negative", "reference_label": "neutral", "reference_split": "dev"}]
    result = evaluate(rows)
    assert result["evaluated"] == 1 and result["coverage"] == pytest.approx(1/3)
    assert result["excluded"] == {"uncertain": 1, "unsupported": 1}
    assert result["report"]["positive"]["f1-score"] == 1
    assert len(result["confusion_matrix"]) == 3
