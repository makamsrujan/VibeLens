from .domain import LABELS


def evaluate(rows, split="test"):
    from sklearn.metrics import classification_report, confusion_matrix
    labelled = [r for r in rows if r.get("reference_label") in LABELS and r.get("reference_split") == split]
    used = [r for r in labelled if r["status"] == "classified" and r["label"] in LABELS]
    excluded = {}
    for row in labelled:
        if row not in used:
            excluded[row["status"]] = excluded.get(row["status"], 0) + 1
    if not used:
        return {"evaluated": 0, "labelled": len(labelled), "excluded": excluded,
                "coverage": 0 if labelled else None, "report": None, "confusion_matrix": None}
    truth, predicted = [r["reference_label"] for r in used], [r["label"] for r in used]
    return {"evaluated": len(used), "labelled": len(labelled), "excluded": excluded,
        "coverage": len(used) / len(labelled), "labels": list(LABELS),
        "report": classification_report(truth, predicted, labels=list(LABELS), output_dict=True, zero_division=0),
        "confusion_matrix": confusion_matrix(truth, predicted, labels=list(LABELS)).tolist()}
