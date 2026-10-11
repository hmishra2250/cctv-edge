#!/usr/bin/env python3
"""Estimate whether a smaller Intel box can carry the current camera load.

Reads Frigate's /api/stats (through `docker exec`, or from a saved file) and
prints the detector's inference time and utilisation, each camera's ffmpeg
CPU, and the same detector load scaled to other Intel GPUs using the
inference times in Frigate's hardware guide for YOLOv9-tiny at 320.
"""
import argparse
import json
import subprocess
import sys

# Inference time in milliseconds for YOLOv9-tiny at 320x320 (Frigate docs).
REFERENCE_MS = {"Intel Iris Xe": 6.0, "Intel N150": 16.0, "Intel N100": 20.0}
NOTE = {"Intel N100": "tiny not listed by Frigate; small is 30 ms, so this is an estimate"}


def load_stats(path, container):
    if path:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    out = subprocess.run(
        ["docker", "exec", container, "curl", "-s", "http://127.0.0.1:5000/api/stats"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(out.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stats", help="a saved /api/stats JSON file")
    parser.add_argument("--container", default="frigate", help="Frigate container name")
    args = parser.parse_args()
    stats = load_stats(args.stats, args.container)

    detectors = stats.get("detectors", {})
    cameras = stats.get("cameras", {})
    detection_fps = sum(c.get("detection_fps", 0) for c in cameras.values())
    print("Detector")
    for name, det in detectors.items():
        ms = det.get("inference_speed", 0)
        busy = detection_fps * ms / 1000
        print(f"  {name}: {ms:.1f} ms per inference, {detection_fps:.1f} detections/s, {busy:.0%} busy")
        for gpu, ref in REFERENCE_MS.items():
            est = detection_fps * ref / 1000
            note = f" ({NOTE[gpu]})" if gpu in NOTE else ""
            print(f"    on {gpu}: ~{ref:.0f} ms, {est:.0%} busy{note}")

    print("Cameras (ffmpeg CPU is from Frigate's process table, in percent of one core)")
    procs = stats.get("processes", {})
    total_cpu = 0.0
    for name, cam in cameras.items():
        pid = str(cam.get("ffmpeg_pid", ""))
        cpu = float((procs.get(pid) or {}).get("cpu", 0) or 0)
        total_cpu += cpu
        print(
            f"  {name}: camera {cam.get('camera_fps', 0):.0f} fps, detect {cam.get('detection_fps', 0):.1f} fps,"
            f" skipped {cam.get('skipped_fps', 0):.1f} fps, ffmpeg {cpu:.0f}% CPU"
        )
    print(f"  all cameras: ffmpeg {total_cpu:.0f}% CPU in total ({total_cpu / 100:.1f} cores)")
    print("Verdict: fine if the N150 detector estimate is well under 100% and the ffmpeg total is under the box's core count.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
