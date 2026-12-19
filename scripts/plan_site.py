#!/usr/bin/env python3
"""Estimate a CCTV site's video capacity and configurable hardware budget."""
from __future__ import annotations

import argparse
import json
import math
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


def _number(name, value, minimum=0.0, maximum=None):
    if not isinstance(value, (float, int)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"{name} is outside its allowed range")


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

    if site.cameras <= 4:
        tier = "Intel N100/N150 or refurbished Intel i5 with iGPU, 8–16GB RAM"
        budget = 17999.0
    elif site.cameras <= 8:
        tier = "Intel i5 with iGPU, 16GB RAM. N100/N150 requires representative load testing"
        budget = 22999.0
    else:
        tier = "Intel i5/Core Ultra with iGPU, 16–32GB RAM. Evaluate a dedicated detector"
        budget = 35000.0
    compute = budget if site.compute_inr is None else site.compute_inr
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
    parser.add_argument("--compute-inr", type=float, help="replace the provisional compute budget")
    parser.add_argument("--storage-inr-per-tb", type=float, default=5000.0, help="planning allowance, replace with a local quote")
    parser.add_argument("--fixed-overhead-inr", type=float, default=0.0, help="camera/network/power/install/support/tax allowance, excluded by default")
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
