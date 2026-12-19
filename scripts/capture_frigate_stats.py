#!/usr/bin/env python3
"""Collect only named camera counters via the Frigate container's loopback API."""
import argparse
import datetime as dt
import http.client
import json
import math
import sys
import time


def counters(row, fields):
    if not isinstance(row, dict):
        return {}
    return {key: row[key] for key in fields if type(row.get(key)) in (int, float)
            and 0 <= row[key] < 1e12 and math.isfinite(row[key])}


def snapshot(stats, names):
    cameras = stats.get("cameras") if isinstance(stats, dict) else None
    if not isinstance(cameras, dict):
        raise ValueError("Missing camera stats")
    fields = ("camera_fps", "process_fps", "skipped_fps", "detection_fps")
    detectors = stats.get("detectors")
    return {
        "captured_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "stats": {
            "cameras": {name: counters(cameras[name], fields) for name in names if name in cameras},
            "detectors": {str(i): counters(row, ("inference_speed",))
                          for i, row in enumerate(detectors.values())} if isinstance(detectors, dict) else {},
        },
    }


def read_local():
    conn = http.client.HTTPConnection("127.0.0.1", 5000, timeout=8)
    try:
        conn.request("GET", "/api/stats")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Stats unavailable")
        body = response.read(4194305)
        if len(body) > 4194304:
            raise ValueError("Response too large")
        return json.loads(body)
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cameras", nargs="+")
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.samples <= 10080 or not 1 <= args.interval <= 60:
        parser.error("Choose 1–10080 samples and an interval of 1–60 seconds")
    for index in range(args.samples):
        if index:
            time.sleep(args.interval)
        try:
            print(json.dumps(snapshot(read_local(), args.cameras), allow_nan=False), flush=True)
        except (ValueError, OSError, http.client.HTTPException):
            # Mark the interrupted capture unusable even when earlier samples looked healthy.
            print('{"error":"capture_interrupted"}', flush=True)
            print("Local Frigate stats unavailable. Capture incomplete.", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
