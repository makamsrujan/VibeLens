"""Publication-time windows. Only status=classified enters sentiment denominators."""
from datetime import timedelta

import pandas as pd

from .domain import LABELS, EXCLUDED, moment


def in_window(rows, start=None, end=None):
    return [r for r in rows if (start is None or moment(r["published_at"]) >= moment(start))
            and (end is None or moment(r["published_at"]) < moment(end))]


def overview(rows, start=None, end=None):
    rows = in_window(rows, start, end)
    counts = {label: sum(r["status"] == "classified" and r["label"] == label for r in rows)
              for label in LABELS}
    total = sum(counts.values())
    return {"eligible": total, "counts": counts,
            "percentages": {k: v / total * 100 if total else None for k, v in counts.items()},
            "excluded": {status: sum(r["status"] == status for r in rows) for status in EXCLUDED}}


def timeline(rows, start, end):
    start, end = pd.Timestamp(moment(start)).floor("min"), pd.Timestamp(moment(end)).floor("min")
    index = pd.date_range(start, max(start, end), freq="1min")
    result = pd.DataFrame(index=index)
    eligible = [r for r in rows if r["status"] == "classified" and r["label"] in LABELS]
    if eligible:
        frame = pd.DataFrame(eligible)
        frame["minute"] = pd.to_datetime(frame["published_at"], utc=True).dt.floor("min")
        grouped = frame.groupby(["minute", "label"]).size().unstack(fill_value=0)
    else:
        grouped = pd.DataFrame()
    for label in LABELS:
        result[label + "_count"] = grouped.get(label, pd.Series(dtype=int)).reindex(index, fill_value=0)
    result["count"] = result[[x + "_count" for x in LABELS]].sum(axis=1)
    for label in LABELS:
        result[label] = result[label + "_count"] / result["count"].replace(0, float("nan")) * 100
    result.index.name = "minute"
    return result.reset_index()


def comparison(rows, at, seconds, observed_until, min_count=5, ended=False):
    at = moment(at)
    before = overview(rows, at - timedelta(seconds=seconds), at)
    after = overview(rows, at, at + timedelta(seconds=seconds))
    pending = after["excluded"]["pending"] > 0 or before["excluded"]["pending"] > 0
    if moment(observed_until) < at + timedelta(seconds=seconds) or pending:
        state = "after-window incomplete" if ended else "collecting data"
    elif min(before["eligible"], after["eligible"]) < min_count:
        state = "insufficient data"
    else:
        state = "ready"
    return {"state": state, "before": before, "after": after}
