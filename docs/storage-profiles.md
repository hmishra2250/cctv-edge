# Storage for a mixed camera site

Storage varies with the camera's actual encoded bitrate, audio, recording hours, retained activity, retention horizon and the number of physical recording copies. The [existing quotation tool](site-quote.md) supports a uniform camera load. This companion calculator accepts groups with different loads and separate disk pools, using the existing planner's retention arithmetic.

Run from the repository root with Python 3.10 or newer. No additional packages are required.

```sh
python3 scripts/storage_profiles.py docs/storage-example.csv \
  --existing nvr=2 --existing edge=.128 --ingress-limit-mbps 100
```

The output is JSON and the tool neither opens streams nor changes recording settings. Its input estimates need measurement on the proposed site before buying hardware or promising retention.

## Inputs

Copy [the example CSV](storage-example.csv) and edit its rows. Keep the column names. Every row describes a group with identical settings in one destination pool. Camera counts accept any positive whole number, including values above 128. Profile names must be unique. Numeric fields must be supplied, except that a blank `peak_video_mbps` uses the average video bitrate and adds a warning.

| Column | Meaning |
| --- | --- |
| `name`, `pool` | Group name and destination disk pool such as `nvr` or `edge`. |
| `cameras` | Number of recording channel copies in the group. |
| `video_mbps` | Mean encoded recording video rate per camera in decimal megabits/s. |
| `audio_kbps` | Mean recorded audio rate per camera in decimal kilobits/s. Use zero when audio is disabled. |
| `peak_video_mbps` | Design peak recording video rate per camera, at least its mean. |
| `substream_mbps` | Additional simultaneous substream rate per camera for the ingress estimate. The substream is assumed to be consumed without being retained on disk. |
| `hours_per_day` | Mean daily hours eligible for both base recording and retained events, greater than zero and at most 24. |
| `base_days`, `base_fraction` | Base retention horizon and fraction of eligible time retained. Continuous recording uses fraction 1. Motion recording might use a measured fraction such as 0.25. |
| `event_days`, `event_fraction` | Event retention horizon and fraction of eligible time covered by the union of retained event windows, including pre/post capture. Overlapping events count once. |
| `write_mode` | `continuous` counts recording all eligible time onto disk before pruning. `selected` counts only the union of intervals selected for retention reaching this destination. |

Within a row, events are a subset of base retained footage when both horizons are positive. Event fraction must then be no greater than base fraction. For an events-only destination set `base_days=0`. Set both horizons to zero to disable retained storage and destination writes for that row. The peak ingress estimate remains available for connected cameras even when retention is disabled.

Separate pools represent separate copies. For an existing NVR recording continuously and an edge machine saving event exports, use one NVR row and one edge row for the relevant cameras. Both copies consume space. The calculator reports recording channel copies, which can exceed the number of physical cameras. It does not infer camera identity or deduplicate rows. A repeated source also contributes another consumer's ingress rate, conservatively assuming independent pulls. Shared restream connections need a network-specific adjustment outside this tool.

## Accounting

A stream at 1 Mbps writes 0.0108 decimal TB in 24 hours. Add audio Mbps to video Mbps and multiply by camera count and eligible hours divided by 24 to obtain the full daily recording amount, `D`.

Retained media TB is calculated as `D × (base_days × base_fraction + max(event_days − base_days, 0) × event_fraction)`. This counts events within the base horizon once. When the base horizon is zero, only events contribute. It assumes a steady retention state, recurring schedule and a stable time-weighted event fraction. Different overnight and weekend schedules can be represented by their average daily eligible hours if the retention period is long enough for that average to apply. Short or irregular schedules require direct measurement.

The default 5% overhead allowance multiplies retained media by 1.05. Divide that amount by 0.8 for the default 20% free-space reserve. Thus a 1 TB allocation holds 0.8 TB of planned data after reserve, before allowing for the modeled overhead. `--reserve-fraction` and `--overhead-fraction` change these assumptions.

Existing capacity is supplied independently for each pool using repeatable `--existing POOL=TB` arguments. Enter decimal TB allocated after any parity/mirroring deductions and before the free-space reserve. Additional capacity is `max(required − existing, 0)` in each pool. Spare NVR capacity cannot cover an edge disk shortage. Omitted capacity is unknown and treated as zero when calculating additional purchases. Unknown pool names are rejected to catch spelling errors.

Annual recorder writes use a 365-day year. In continuous write mode they are `D × 365 × (1 + overhead_fraction)` whenever any footage is retained. Selected writes additionally multiply by the larger active retained fraction. Retaining events for more days increases required capacity without increasing daily writes. Recording everything and deleting it later still produces continuous writes. Use `continuous` for a recorder that spools continuous segments to disk before retention pruning. Use `selected` for a destination receiving only selected clips. Camera SD writes, decode buffers, host caches, system logs, snapshots and unrelated workloads are excluded. Disk reserve affects capacity rather than write volume.

Peak ingress sums the specified simultaneous video peaks, audio rates and additional substreams across recording copies. A recording schedule does not lower simultaneous peak demand. `--ingress-limit-mbps` performs a numeric comparison against that sum. This excludes protocol overhead and does not certify NIC, recorder, storage controller, packet loss or decoder performance. Confirm peaks and add the required reserve to the supplied rates or reduce the usable limit before comparing.

## Worked estimate

The example has seven base camera channels in an NVR pool and two additional event-copy channels in an edge pool. The entrance event copy carries the entrance stream. The indoor event copy represents a separate 12-hour selection from an indoor camera with audio disabled. Its fractions are illustrative assumptions.

Four indoor channels use 2 Mbps video plus 64 kbps audio, fourteen days of continuous footage and thirty days of events at 5%. One entrance channel uses 4 Mbps video plus 64 kbps audio, thirty days continuous and sixty days events at 10%. Two office channels use 1 Mbps for twelve hours daily with seven days retention. The edge holds thirty days of entrance events at 3% and indoor events at 5% of twelve hours.

With the default overhead and reserve the resulting estimates are the following.

| Quantity | NVR pool | Edge pool |
| --- | --- | --- |
| Required allocated disk | 3.732289 TB | 0.073109 TB |
| Existing allocated disk | 2 TB | 0.128 TB |
| Additional allocated disk needed | 1.732289 TB | 0 TB |
| Recorder destination writes per year | 55.132812 TB | 0.711594 TB |

Total required allocated capacity is 3.805398 TB across the pools. Summed design peak ingress is 42.034 Mbps under independent pulls, below the supplied 100 Mbps comparison limit. These are calculated estimates. They are not footage measurements or hardware acceptance results.

An installer must purchase compatible whole drives. If the NVR has one occupied 2 TB bay and no free bay, the extra 1.732289 TB requirement may mean replacing its existing drive with a supported 4 TB or larger drive. The script reports incremental allocation, so replacement purchase size must be checked separately. Confirm each recorder's maximum drive size, bays and total bandwidth. Redundancy reduces usable capacity, and drive workload ratings need the actual allocation of writes across disks. Consult [the hardware guide](hardware.md) and [recorder options](recorder-options.md) for the broader quotation inputs.

## Verification

```sh
python3 -m unittest discover -s scripts -p 'test_storage_profiles.py' -v
```

The tests exercise decimal units, audio and schedule scaling, retention overlap, shorter event horizons, selected versus continuous writes, pool isolation, additive groups, counts above 128, input rejection, CSV parsing and the worked estimate. The calculator uses the same base/event union implementation as `plan_site.py`.
