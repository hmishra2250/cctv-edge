# Review events using site rules

`incident_review.py` turns a local JSON export of completed Frigate object events into a review queue. It uses the Python standard library, makes no network requests and needs no GPU. The output contains event IDs and camera IDs for linking back to evidence. It does not read images or infer identity. A person reviews each candidate before action.

Run the included invented example from the repository root.

```sh
python3 scripts/incident_review.py scripts/fixtures/incident-events.json \
  --policy scripts/fixtures/incident-policy.json --output /tmp/incident-review.json
python3 -m unittest discover -s scripts -p test_incident_review.py -v
```

The example accepts five tracks and produces three candidates. They represent after-hours stockroom activity, a long entrance track and three separate activity groups at the side camera.

## From the web dashboard

Open **Events → Review activity**. Choose a zone, completed person track duration, evidence availability or a site-local start-time range. A 22:00–06:00 window includes the start and excludes the end. A selected date still limits results to that calendar date. Clear the date or export adjacent dates for a shift spanning midnight. The browser matches track starts. The offline policy can detect a track that crosses closing time.

Choose **Export filtered events (JSON)**. All filtered, loaded rows are exported, including those beyond the first 60 thumbnails. A filename ending in `-partial.json` indicates a degraded or truncated response. A regular filename still reflects the selected filters and source availability. Keep this metadata private. Images, recognition names, descriptions and credentials are excluded. Substitute this file for the example events JSON above. For incident review, start with all hours, durations and evidence states so that the policy sees short tracks, pending media and related activity. Check skipped events. The queue does not infer missing footage.

The mobile browser smoke test uses a UTC test server, a 125-record truncated fixture, 60 initial cards and 120 after expansion. It checks a filtered download with one record, redaction and the partial filename in WebKit and Chromium at iPhone and Pixel viewport sizes. Physical devices remain a separate acceptance step.

## Input and policy

Supply a JSON array of flat Frigate event records with `id`, `camera`, `label`, `start_time`, `end_time` and `top_score`, falling back to `score` or `data.score` when `top_score` is absent. Times must be finite Unix epoch seconds. Supply `entered_zones` or `zones` as a string array for zone rules and `false_positive` when present. Ongoing events are skipped. The existing live evidence export uses camelCase fields and omits zones, so it requires an explicit conversion from the original Frigate event data before use here.

Only the declared fields are emitted. Arbitrary extra metadata is discarded. Use stable event IDs from Frigate. Identical duplicate rows count once. Conflicting rows for the same accepted event ID exclude that ID and are reported. Incomplete, invalid, excluded-camera, excluded-label and low-score rows receive skip reasons. Review these counts alongside the queue.

Copy the example policy and edit it for the site. The defaults are the following.

| Field | Default | Meaning |
| --- | --- | --- |
| `timezone` | `Asia/Kolkata` | Installed IANA timezone used for local hours |
| `open_time`, `close_time` | `09:00`, `20:00` | Daily opening inclusive, closing exclusive, minute resolution |
| `open_days` | `[0,1,2,3,4,5,6]` | Weekdays whose shifts start, Monday zero |
| `restricted_zones` | `[]` | Exact Frigate zone names, opt in to the after-hours rule |
| `labels` | `["person"]` | Exact detector labels to consider |
| `cameras` | `[]` | All cameras, or an explicit list |
| `min_score` | `0.6` | Minimum detector score to consider |
| `dwell_seconds` | `120` | Minimum union duration of tracked intervals |
| `merge_gap_seconds` | `10` | Maximum gap for combining tracks on the same camera and label |
| `repeat_window_seconds` | `900` | Rolling start-time window for separate activity groups |
| `repeat_visits` | `3` | Minimum groups in that window |

An overnight shift from `20:00` to `06:00` belongs to the weekday when it starts. Equal opening and closing times mean 24-hour opening on each listed weekday. An empty weekday list means always closed. Holidays and multiple daily shifts require a future policy extension. Time checks traverse real UTC minute boundaries and convert to local time, covering repeated and skipped hours during daylight saving transitions. Correct camera clock synchronization remains necessary.

## What each candidate means

- `after_hours_restricted_zone_review` requires a track that touched a configured zone and also overlaps closed hours. The event export does not provide zone entry timestamps. The overlap creates a candidate for checking the clip, with no proof the object occupied that zone during closed hours.
- `long_track_review` uses the union of event intervals in a merged camera/label group. Overlapping tracks count elapsed time once and tracking gaps add no time. Stationary and occluded time can still appear in a track. This value does not measure continuous presence inside a particular zone.
- `repeated_activity_review` counts separate groups with starts inside the configured window ending at the current group start. It includes related event IDs for review. Groups can involve different people. The rule cannot identify repeat visitors or connect people across cameras. A series can produce several successive candidates when additional groups arrive.

Grouping combines overlapping tracks or gaps up to the threshold to reduce repeated review for one period of activity. It can also merge distinct objects. Tune the gap with annotated site examples. Stable incident IDs are derived from sorted event IDs, camera and label for an unchanged export. A wider export can change grouping and IDs, so this batch tool does not provide durable notification deduplication.

Detector scores remain uncalibrated. Labels, false-positive filtering and missing tracks can create both false positives and missed incidents. This queue has no automatic notifications, enforcement or evidence deletion. It is a useful review feature for low-cost appliances, with labelled real-site evaluation still required before quoting detection accuracy.

For evaluation, label incidents and normal periods from day/night clips with permission. Measure incident recall, false review candidates per camera/day, time to a usable clip, duplicate workload and missing-camera coverage. Keep exact detector, threshold, schedule, zone and export version with each run. Compare to the existing review workflow before enabling the feature in the web application.
