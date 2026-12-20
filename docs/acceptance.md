# What to sell and how to prove it works

A customer needs usable evidence, a working recorder during an internet outage and a manageable number of alerts. Start by agreeing which incidents matter, which cameras cover them, the required continuous history, maximum delay, playback devices and who must review an alert. A pilot price requires both a bill of materials and a test record.

## Three installation choices

| Requirement | Minimum setup to investigate | What changes the quote |
| --- | --- | --- |
| Record and retrieve | Existing working recorder or correctly sized DVR/NVR, disks and backup power | Check footage at the oldest promised time, concurrent export, failed disk indication and camera clock alignment. Avoid a separate computer if native features suffice. |
| Review activity on an existing system | Keep the recorder, add a qualified Intel host for CCTV Edge, detect on verified substreams and retain event media separately | Generic RTSP handles live video and detection. Dahua-compatible archive calls are required for integrated replay and backfill. Test each function against the actual firmware. |
| Several buildings or high camera counts | Distribute recording and analytics by building, PoE closet or recorder. Allocate unique site/camera identifiers. Size uplinks including playback and failover. | The site planner can split counts. A unified multi-site control plane, failover, secure remote updates, tenancy and delegated staff roles still need implementation and verification. |

For a shop quote, combine the [five-camera materials example](india-five-camera.md), [wire and UPS allowance](wiring.md), [recorder and storage evidence](storage-market.md) and [computer comparison](low-cost-compute.md). At 2 Mbps × 5 continuous cameras × 14 days, 2 TB with a 20% reserve leaves only 88 GB for unbudgeted data. Another 64 kbps of audio per camera consumes 48.384 GB of that. Allowing 5% overhead on the combined payload requires 2.048 TB nominal. Quote the next compatible size or verify lower measured demand. Record the actual byte rate with the [archive audit](audit-recordings.md), then use the [mixed calculator](storage-profiles.md). Do not price the same disk twice.

## Installation and failure checks

1. Inventory recorder model, firmware, cameras, cable routes, actual channel IDs, power, authoritative clock and supported main/low profiles. Use [network diagnostics](network.md) from the intended host. Place the private recorder and cameras on a restricted network. Keep the viewing endpoint authenticated, with individual installation credentials. Never publish RTSP or the gateway admin API.
2. Establish an unchanged baseline. Measure day, sunset, night, power return, peak motion and quiet hours. Save only authorized local samples. Compare timestamps with the recorder. Check faces and object detail needed by the customer at the actual distance, including moving subjects, backlight and IR glare. Check the original recording separately from browser derivatives.
3. Change one setting at a time. Share camera sessions, skip unnecessary audio discovery on video-only sites, limit visible grid tiles, stop hidden clients and packet-copy compatible streams. Compare the same labelled replay after changing resolution, codec, bitrate, frame rate, motion masks or model. A faster detector with missing incidents is a regression. Preserve original storage policy unless the customer chooses another coverage period.
4. Repeat with the maximum simultaneous viewers, export and archive processing. Use the [capture checker](frigate-pilot-acceptance.md) and inspect decoder logs, dropped frames, hardware memory, load, wall watts and temperature. Include startup results. Verify every camera by source, including playable clips across recording boundaries. Run at least a day/night cycle and extend to the promised retention horizon. The short synthetic five-camera runs do not certify a customer appliance.
5. In an isolated acceptance setup, test one camera offline, recorder unreachable, full-disk rollover, loss of internet, analytics restart and controlled power recovery. Confirm the recorder continues independently when analytics stops. Confirm stale credentials or disconnected sources show an outage rather than an empty incident list. Check that recording resumes and that missing intervals are visible. Do not induce a failure in a live customer archive.
6. Record rollback settings, firmware, serials and a dated quote including GST, labour, connectors, maintenance, replacement drives, energy and margin. Repeat the checks after updates. Revert the trial change on a quality, stability or coverage regression.

## Measuring event quality

Use the [incident reviewer](incident-review.md) for after-hours restricted-zone candidates, long tracks and repeated activity. These are review cues. A long person's track can cross several zones. Use [Frigate loitering and inertia](https://docs.frigate.video/configuration/zones/) where time in a particular zone matters. Label ordinary visitors, deliveries, staff movements and false alarms as well as staged incidents. Include night glare, rain, crowds and small or occluded subjects.

Run two detectors or settings on the **same** annotated replay. Supply three JSON arrays with unique event IDs, camera, label and start/end times in seconds on a shared clock. The field names match the [fixture](../scripts/fixtures/incident-events.json). Establish the reference intervals independently from human review. Use completed, untruncated exports over identical intervals with identical camera names and no active UI filters. Ensure the detector runs use the replay clock. Separate by scene and camera to reveal local failures.

```sh
python3 scripts/compare_events.py labels.json baseline.json candidate.json --iou 0.5
```

The tool matches predictions chronologically to the best remaining same-camera, same-label interval by temporal intersection over union. It reports precision, recall, unmatched predictions, missed labels, newly missed IDs and recovered IDs. Exit 1 means a previously detected reference was lost or unmatched predictions increased. Exit 2 means invalid inputs. Exit 0 means no regression by these tests only. Both systems can miss the same incident. The greedy assignment can be ambiguous with simultaneous people. Check the listed IDs against video and separately score per-camera false alarms per reviewed hour, alert delay and small-object recall. Labels describe intervals, not identities or bounding boxes. File and camera IDs can be sensitive. Keep real exports out of Git.

## Detector development and product gaps

Start with site-specific zones, direction or dwell requirements and a confirmed person/vehicle detector. Use a crop classifier only for a documented gap such as detecting a closed shutter during business hours, an obstructed exit or an obscured lens. For a custom model, obtain permission for local training samples, label difficult negatives and missed events, split by site and date before extracting near-duplicate frames, tune on validation data and lock the independent test clips. Compare CPU and Intel inference to the original model in shadow mode. Recheck rare cases after quantization. Keep recording independent of model availability and review licenses before redistributing weights.

Other systems already support [intrusion and directional people counting](https://kb.synology.com/en-nz/SurveillanceStation/help/SurveillanceStation/dva_task?version=8) and [alarm webhooks](https://help.ui.com/hc/en-us/articles/25478744592023-Send-UniFi-Protect-Alerts-to-Web-Services-using-Webhooks). Measure time to find the correct clip, missed incidents, false alarms per open and closed hour, downtime and installed cost against the customer's current setup. Prospective improvements include delivery acknowledgments, escalation, camera health and tamper alerts, an audit trail and per-role access. No comparative customer trial supports claiming provider superiority.

For a quick check of the recording path, use [archive gaps and clip inspection](incident-review.md#find-missing-or-unusable-video). For a known recording that is too dark or static, compare a sample from the same time of day before deciding to dispatch a technician.
