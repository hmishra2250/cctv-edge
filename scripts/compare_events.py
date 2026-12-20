#!/usr/bin/env python3
"""Compare two detector exports on one manually labelled replay. Local files only."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path


def validated(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected JSON array")
    ids = set()
    for row in rows:
        if not isinstance(row, dict) or any(not isinstance(row.get(k), str) or not row[k].strip()
                                            for k in ("camera", "label", "id")):
            raise ValueError("Require camera, label and id")
        if row["id"] in ids:
            raise ValueError("Duplicate event ID")
        ids.add(row["id"])
        if any(type(row.get(k)) not in (float, int) or not math.isfinite(row[k]) or row[k] < 0
               for k in ("start_time", "end_time")) or row["end_time"] <= row["start_time"]:
            raise ValueError("Require finite completed events on a common clock")
    return rows


def score(truth, candidates, threshold):
    # Chronological one-to-one matching, preferring the largest temporal
    # intersection over union among unassigned events on the same channel.
    expected = defaultdict(list)
    for event in truth:
        expected[event["camera"], event["label"]].append(event)
    matched = set()
    extras = []
    for event in sorted(candidates, key=lambda e: (e["start_time"], e["id"])):
        best, chosen = 0, None
        for actual in expected[event["camera"], event["label"]]:
            if actual["id"] in matched:
                continue
            intersection = min(event["end_time"], actual["end_time"]) - max(event["start_time"], actual["start_time"])
            if intersection <= 0:
                continue
            union = max(event["end_time"], actual["end_time"]) - min(event["start_time"], actual["start_time"])
            if intersection / union > best:
                best, chosen = intersection / union, actual["id"]
        if best >= threshold:
            matched.add(chosen)
        else:
            extras.append(event["id"])
    return dict(matched=len(matched), missed_ids=sorted({t["id"] for t in truth} - matched),
                unmatched_prediction_ids=extras, recall=len(matched)/len(truth),
                precision=len(matched)/len(candidates) if candidates else None)


def compare(labels, baseline, candidate, threshold=.5):
    if not 0 < threshold <= 1 or not labels:
        raise ValueError("Require nonempty truth and temporal IoU in (0, 1]")
    truth = sorted(validated(labels), key=lambda e: (e["start_time"], e["id"]))
    old = score(truth, validated(baseline), threshold)
    new = score(truth, validated(candidate), threshold)
    lost = set(new["missed_ids"]) - set(old["missed_ids"])
    added = set(old["missed_ids"]) - set(new["missed_ids"])
    return dict(label_count=len(truth), temporal_iou=threshold, baseline=old, candidate=new,
                newly_missed_ids=sorted(lost), recovered_ids=sorted(added),
                regression=bool(lost) or len(new["unmatched_prediction_ids"]) > len(old["unmatched_prediction_ids"]),
                review_required=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("labels", "baseline", "candidate"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--iou", type=float, default=.5)
    args = parser.parse_args()
    try:
        report = compare(*(json.loads(p.read_text()) for p in (args.labels, args.baseline, args.candidate)), args.iou)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return int(report["regression"])


if __name__ == "__main__":
    raise SystemExit(main())
