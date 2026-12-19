#!/usr/bin/env python3
"""Export continuous and NVR-assisted planning scenarios as a spreadsheet-ready CSV."""
import argparse
import csv
from dataclasses import replace
import sys

from plan_site import Site, plan


def export(stream, counts, base):
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("cameras", "Mbps_per_camera", "peak_Mbps_per_camera", "recording_days",
                     "edge_event_days", "event_fraction", "free_fraction", "recorder_comparison",
                     "spare_channels", "average_in_Mbps", "design_peak_in_Mbps",
                     "continuous_TB", "events_only_edge_TB", "analytics_hosts_x_cameras",
                     "provisional_site_compute_INR"))
    for count in counts:
        p = plan(replace(base, cameras=count, reuse_nvr=True))
        writer.writerow((count, base.bitrate_mbps, base.peak_mbps or base.bitrate_mbps,
                         base.retention_days, base.event_days, base.event_duty_factor,
                         base.free_fraction, p["recorder_layout"], p["spare_channels"],
                         p["recording_mbps"], p["peak_recording_mbps"], round(p["nvr_capacity_tb"], 6),
                         round(p["edge_capacity_tb"], 6), p["node_layout"], p["compute_inr"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, default=128)
    parser.add_argument("--also", nargs="*", type=int, default=[])
    parser.add_argument("--bitrate-mbps", type=float, default=2)
    parser.add_argument("--peak-mbps", type=float)
    parser.add_argument("--retention-days", type=float, default=7)
    parser.add_argument("--event-days", type=float, default=30)
    parser.add_argument("--event-duty-factor", type=float, default=.05)
    parser.add_argument("--free-fraction", type=float, default=.2)
    parser.add_argument("--cameras-per-node", type=int, default=16)
    parser.add_argument("--recorder-channels", type=int)
    parser.add_argument("--recorder-mbps", type=float)
    options = vars(parser.parse_args())
    end = options.pop("through")
    extras = sorted(set(options.pop("also")))
    if end < 1 or any(n < 1 for n in extras):
        parser.error("camera counts must be positive")
    from itertools import chain
    try:
        export(sys.stdout, chain(range(1, end + 1), (n for n in extras if n > end)), Site(**options))
    except (ValueError, OverflowError) as exc:
        parser.error(str(exc))
