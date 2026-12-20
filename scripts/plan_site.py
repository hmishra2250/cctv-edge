#!/usr/bin/env python3
"""Estimate a CCTV site's video capacity and configurable hardware budget."""
from __future__ import annotations

import argparse
import json
import math
from fractions import Fraction
from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    cameras: int = 4
    bitrate_mbps: float = 2.0
    retention_days: float = 7.0
    mode: str = "continuous"
    duty_factor: float = 0.25
    event_days: float = 0.0
    event_duty_factor: float = 0.05
    free_fraction: float = 0.20
    reuse_nvr: bool = False
    available_tb: float | None = None
    nvr_available_tb: float | None = None
    compute_inr: float | None = None
    storage_inr_per_tb: float = 5000.0
    fixed_overhead_inr: float = 0.0
    recorder_channels: int | None = None
    recorder_mbps: float | None = None
    peak_mbps: float | None = None
    cameras_per_node: int = 16
    detector_p95_ms: float | None = None
    detect_fps: float = 3.0
    regions_per_frame: int = 1
    detector_reserve: float = 0.30


def _number(name, value, minimum=0.0, maximum=None):
    if not isinstance(value, (float, int)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"{name} is outside its allowed range")


# Reference tiers for comparing quotes. An installed SKU overrides this list.
CHANNEL_TIERS = (4, 8, 16, 32, 64, 128)


def _layout(groups):
    return " + ".join(f"{units} × {channels}" for units, channels in groups if units)


def topology(site: Site) -> dict:
    for name in ("cameras_per_node", "recorder_channels"):
        value = getattr(site, name)
        if name == "recorder_channels" and value is None:
            continue
        if type(value) is not int or value <= 0:
            raise ValueError(f"{name} must be a positive whole number")
    peak = site.peak_mbps if site.peak_mbps is not None else site.bitrate_mbps
    _number("peak_mbps", peak, site.bitrate_mbps)
    if site.recorder_mbps is not None and site.recorder_channels is None:
        raise ValueError("Enter the recorder channel rating with its incoming Mbps limit")
    count = site.cameras
    if site.recorder_channels is None:
        # Use full 128-channel groups and size only the remainder to avoid a
        # second 128-channel recorder for one extra stream.
        full, rest = divmod(count, CHANNEL_TIERS[-1])
        tail = next(t for t in CHANNEL_TIERS if t >= rest)
        rated = usable = CHANNEL_TIERS[-1] if full else tail
        units = full + int(bool(rest))
        spare = tail - rest if rest else 0
        layout = _layout([(units, rated)] if tail == rated or not rest else [(full, rated), (1, tail)])
    else:
        rated = usable = site.recorder_channels
        if site.recorder_mbps is not None:
            _number("recorder_mbps", site.recorder_mbps)
            usable = min(rated, Fraction(str(site.recorder_mbps)) // Fraction(str(peak)))
            if usable < 1:
                raise ValueError("One camera exceeds the recorder incoming bandwidth limit")
        units = (count + usable - 1) // usable
        spare = units * usable - count
        layout = _layout([(units, rated)])
    # One serial inference worker per node. Keep whole cameras on the same node.
    _number("detect_fps", site.detect_fps, .001, 1000)
    if type(site.regions_per_frame) is not int or not 1 <= site.regions_per_frame <= 10000:
        raise ValueError("regions_per_frame must be a positive integer up to 10000")
    _number("detector_reserve", site.detector_reserve, maximum=1)
    if site.detector_reserve == 1:
        raise ValueError("detector_reserve must be below 1")
    limit = site.cameras_per_node
    service_ms = None
    if site.detector_p95_ms is not None:
        _number("detector_p95_ms", site.detector_p95_ms, .001)
        service_ms = Fraction(str(site.detector_p95_ms)) * Fraction(str(site.detect_fps)) * site.regions_per_frame
        budget = 1000 * (1 - Fraction(str(site.detector_reserve)))
        limit = min(limit, budget // service_ms)
        if limit < 1:
            raise ValueError("One busy camera exceeds the detector budget. Test a faster detector or host.")
    nodes = (count + limit - 1) // limit
    base, extra = divmod(count, nodes)
    return {
        "effective_cameras_per_node": limit,
        "busy_detector_ms_per_second": float(service_ms * (base + int(bool(extra)))) if service_ms else None,
        "node_count": nodes, "max_node_cameras": base + int(bool(extra)),
        "node_layout": _layout([(extra, base + 1), (nodes - extra, base)]),
        "recording_mbps": count * site.bitrate_mbps, "peak_recording_mbps": count * peak,
        "recorder_channels": rated, "recorder_units": units,
        "usable_channels_per_recorder": usable, "spare_channels": spare,
        "recorder_layout": layout,
    }


def plan(site: Site) -> dict:
    """Compute decimal TB, including overlapping policies exactly once.

    Events are assumed to be a subset of the base retained footage. With an
    existing NVR, continuous footage stays there and edge storage holds events.
    """
    if isinstance(site.cameras, bool) or not isinstance(site.cameras, int) or site.cameras < 1:
        raise ValueError("cameras must be a positive integer")
    for name in ("bitrate_mbps", "retention_days", "event_days", "storage_inr_per_tb", "fixed_overhead_inr"):
        _number(name, getattr(site, name))
    if site.bitrate_mbps == 0:
        raise ValueError("bitrate_mbps must be positive")
    for name in ("duty_factor", "event_duty_factor"):
        _number(name, getattr(site, name), maximum=1.0)
    _number("free_fraction", site.free_fraction, maximum=1.0)
    if site.free_fraction == 1:
        raise ValueError("free_fraction must be below 1")
    for name in ("available_tb", "nvr_available_tb", "compute_inr"):
        if getattr(site, name) is not None:
            _number(name, getattr(site, name))
    if site.mode not in ("continuous", "motion", "events"):
        raise ValueError("mode must be continuous, motion or events")
    base_duty = {"continuous": 1.0, "motion": site.duty_factor, "events": site.event_duty_factor}[site.mode]
    if not site.reuse_nvr and site.retention_days and site.event_days and site.event_duty_factor > base_duty:
        raise ValueError("event_duty_factor must not exceed the base retained duty factor")

    daily_tb = site.cameras * site.bitrate_mbps * 0.0108
    if site.reuse_nvr:
        edge_raw = daily_tb * site.event_days * site.event_duty_factor
        nvr_raw = daily_tb * site.retention_days
    else:
        edge_raw = daily_tb * (
            site.retention_days * base_duty
            + max(site.event_days - site.retention_days, 0.0) * site.event_duty_factor
        )
        nvr_raw = 0.0
    edge_tb = edge_raw / (1 - site.free_fraction)
    nvr_tb = nvr_raw / (1 - site.free_fraction)

    sizing = topology(site)
    per_node = sizing["max_node_cameras"]
    if per_node <= 4:
        tier = "Intel N100/N150 or refurbished Intel i5 with iGPU, 8–16GB RAM"
        budget = 17999.0
    elif per_node <= 8:
        tier = "Intel i5 with iGPU, 16GB RAM. N100/N150 requires representative load testing"
        budget = 22999.0
    else:
        tier = "Intel i5/Core Ultra with iGPU, 16–32GB RAM. Evaluate a dedicated detector"
        budget = 35000.0
    if per_node > 16:
        if site.compute_inr is None:
            raise ValueError("Over 16 cameras per node requires a custom total site compute quote")
        tier = "Custom server and detector sizing, validate under simultaneous load"
    compute = budget * sizing["node_count"] if site.compute_inr is None else site.compute_inr
    # Existing NVR disks are treated as already owned. Only their shortfall is priced.
    nvr_extra = max(nvr_tb - (site.nvr_available_tb or 0.0), 0.0) if site.reuse_nvr else 0.0
    edge_extra = max(edge_tb - (site.available_tb or 0.0), 0.0)
    storage_cost = (edge_extra + nvr_extra) * site.storage_inr_per_tb
    warnings = [
        "Compute tiers are planning candidates. Camera count alone cannot certify capacity.",
        "Storage excludes audio, snapshots, exports, databases, filesystem overhead and bitrate peaks.",
        "Duty factors are assumptions until measured on representative day/night and busy-scene footage.",
        "Storage cost is a linear estimate. Buy whole supported disks and verify their write endurance.",
    ]
    if site.detector_p95_ms is not None:
        warnings.append(
            f"Detector screening uses {site.detector_p95_ms:g} ms p95 × {site.detect_fps:g} FPS × "
            f"{site.regions_per_frame} regions on each active camera, with {site.detector_reserve:.1%} time reserved. "
            f"Plan up to {sizing['effective_cameras_per_node']} cameras per host under these assumptions. "
            f"The busiest host uses {sizing['busy_detector_ms_per_second']:.1f} ms/s of serial inference. "
            "Measure decode, queue delays and event recall under simultaneous motion on the quoted hardware."
        )
        if site.compute_inr is not None and sizing['node_count'] > 1:
            warnings.append(f"Confirm your total compute quote covers all {sizing['node_count']} hosts.")
    if site.peak_mbps is None:
        warnings.append("Peak input defaults to the average. Measure busy-scene peak Mbps per camera including overhead.")
    if site.recorder_mbps is None:
        warnings.append("Recorder layout checks channels only. Confirm incoming bandwidth, PoE, bays and playback limits.")
    elif sizing["usable_channels_per_recorder"] < site.recorder_channels:
        warnings.append("Incoming bandwidth reduces usable recorder inputs below the rated channel count.")
    if sizing["recorder_units"] > 1:
        warnings.append("Multiple recorders are required for this layout. Confirm usable storage separately on each recorder.")
    if sizing["node_count"] > 1:
        warnings.append("Node groups are a planning split. Budget networking and site integration separately.")
    if site.available_tb is not None and edge_tb > site.available_tb:
        warnings.append("Edge storage capacity is below the estimated requirement.")
    if site.reuse_nvr:
        warnings.append("NVR reuse requires per-channel accessible streams and verified recording/export retention.")
        if site.mode != "continuous":
            warnings.append("NVR reuse models existing continuous recording regardless of the edge mode argument.")
        if site.nvr_available_tb is None:
            warnings.append("Existing NVR capacity is unknown. Its entire calculated requirement is budgeted.")
        elif nvr_tb > site.nvr_available_tb:
            warnings.append("NVR storage capacity is below the estimated requirement.")
        if site.event_days == 0:
            warnings.append("No edge clips will be retained. Set event_days above zero to budget event storage.")
    if site.cameras >= 8:
        warnings.append("Validate simultaneous motion, detector latency, decode throughput and dropped frames before sale.")
    if site.mode != "continuous" and not site.reuse_nvr:
        warnings.append("Footage outside the selected retention policy is discarded.")
    if site.fixed_overhead_inr == 0:
        warnings.append("Fixed overhead is excluded. Add cameras, PoE, UPS, cabling, enclosures, installation, support and taxes as applicable.")
    return {
        **sizing,
        "cameras": site.cameras,
        "mode": site.mode,
        "reuse_nvr": site.reuse_nvr,
        "video_tb_per_day_continuous": daily_tb,
        "edge_video_raw_tb": edge_raw,
        "edge_capacity_tb": edge_tb,
        "nvr_video_raw_tb": nvr_raw,
        "nvr_capacity_tb": nvr_tb,
        "additional_edge_capacity_tb": edge_extra,
        "additional_nvr_capacity_tb": nvr_extra,
        "free_fraction": site.free_fraction,
        "compute_candidate": tier,
        "compute_inr": compute,
        "compute_price_source": "planning allowance" if site.compute_inr is None else "user supplied",
        "storage_inr_per_tb": site.storage_inr_per_tb,
        "storage_inr": storage_cost,
        "fixed_overhead_inr": site.fixed_overhead_inr,
        "estimated_total_inr": compute + storage_cost + site.fixed_overhead_inr,
        "warnings": warnings,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cameras", type=int, default=4)
    parser.add_argument("--bitrate-mbps", type=float, default=2.0, help="measured recording bitrate per camera, decimal Mbps")
    parser.add_argument("--retention-days", type=float, default=7.0)
    parser.add_argument("--mode", choices=("continuous", "motion", "events"), default="continuous")
    parser.add_argument("--duty-factor", type=float, default=0.25, help="fraction of footage retained in motion mode")
    parser.add_argument("--event-days", type=float, default=0.0, help="event policy horizon, or edge event retention when reusing an NVR")
    parser.add_argument("--event-duty-factor", type=float, default=0.05, help="fraction of time covered by retained events, including pre/post capture")
    parser.add_argument("--free-fraction", type=float, default=0.20)
    parser.add_argument("--reuse-nvr", action="store_true")
    parser.add_argument("--available-tb", type=float, help="existing edge disk allocation, decimal TB")
    parser.add_argument("--nvr-available-tb", type=float, help="existing NVR disk allocation, decimal TB")
    parser.add_argument("--compute-inr", type=float, help="total compute quote across all nodes")
    parser.add_argument("--cameras-per-node", type=int, default=16, help="planning limit per analytics host")
    parser.add_argument("--recorder-channels", type=int, help="actual channel rating per identical NVR")
    parser.add_argument("--recorder-mbps", type=float, help="usable incoming Mbps per recorder, after reserves")
    parser.add_argument("--peak-mbps", type=float, help="peak incoming Mbps per camera, including overhead")
    parser.add_argument("--storage-inr-per-tb", type=float, default=5000.0, help="planning allowance, replace with a local quote")
    parser.add_argument("--fixed-overhead-inr", type=float, default=0.0, help="camera/network/power/install/support/tax allowance, excluded by default")
    parser.add_argument("--detector-p95-ms", type=float, help="measured p95 milliseconds per region, optional")
    parser.add_argument("--detect-fps", type=float, default=3, help="busy detector frames per camera per second")
    parser.add_argument("--regions-per-frame", type=int, default=1)
    parser.add_argument("--detector-reserve", type=float, default=.30, help="fraction of time kept available")
    parser.add_argument("--json", action="store_true", help="emit structured output")
    args = vars(parser.parse_args(argv))
    json_output = args.pop("json")
    try:
        result = plan(Site(**args))
    except ValueError as error:
        parser.error(str(error))
    if json_output:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{result['cameras']} cameras, {result['mode']} retention")
        print(f"Recorder comparison (units × channels) {result['recorder_layout']}, {result['spare_channels']} usable spare inputs")
        print(f"Recording average {result['recording_mbps']:g} Mbps, design peak {result['peak_recording_mbps']:g} Mbps")
        print(f"Analytics allocation (hosts × cameras) {result['node_layout']}")
        print(f"Edge capacity {result['edge_capacity_tb']:.3f} decimal TB")
        if result["reuse_nvr"]:
            print(f"Existing NVR capacity needed {result['nvr_capacity_tb']:.3f} decimal TB")
        print(f"Compute candidate {result['compute_candidate']}")
        print(f"Planning total INR {result['estimated_total_inr']:,.0f}")
        for warning in result["warnings"]:
            print(f"Warning — {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
