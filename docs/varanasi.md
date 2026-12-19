# CCTV site sizing and Varanasi pilot

This is a planning guide verified on 20 December 2026. The calculator produces storage estimates and configurable hardware budgets. Representative camera tests are required before promising a customer a configuration or retention duration.

## Which packages to offer first

Start with two to four cameras for a small shop, five to eight for a shop with separate entrances or a stockroom, and nine to sixteen for a larger property. Sell the installed count the customer actually needs. Offer a single-camera option for a specific blind spot. Treat 17–32, 33–64, 65–128 and larger sites as surveyed jobs, with an explicit network, storage and compute design. These are suggested sales packages based on [Indian listings and Varanasi procurement examples](india-market.md). They are not market shares.

A useful first demo is 6 cameras on an 8-input recorder. Another is 15 on a 16-input recorder, matching a [Varanasi bank requirement on page 71](https://punjabandsind.bank.in/system/uploads/tender/7911_2025070511461390889.pdf). At an assumed 2 Mbps per camera and 20% free space, 15 cameras need 2.835 TB for seven continuous days or 12.15 TB for 30 days. Two 4 TB disks without redundancy would cover about 19.75 days under those assumptions. The tender is evidence of requested hardware. Actual bitrate, RAID configuration and measured retention would change the result.

## Count cameras separately from recorder inputs

The [interactive estimator](site-quote.md) and CLI support any positive whole count. The [135-row reference matrix](site-matrix.csv) covers every count 1–128, followed by 129, 160, 192, 200, 256, 320 and 425. It assumes 2 Mbps average, 4 Mbps peak, seven days continuous on an existing recorder, thirty days of separate edge events at 5% duty, and 20% free space. Each row is a single scenario. The two storage columns refer to different devices.

```sh
python3 scripts/site_matrix.py --peak-mbps 4 --also 129 160 192 200 256 320 425 > docs/site-matrix.csv
python3 scripts/plan_site.py --cameras 15 --recorder-channels 16 --reuse-nvr --nvr-available-tb 8 --event-days 30
python3 scripts/plan_site.py --cameras 128 --recorder-channels 128 --recorder-mbps 400 --peak-mbps 4 --cameras-per-node 8
```

Without a specific SKU, the recorder comparison fills 128-input groups and sizes the final group using a 4/8/16/32/64/128 catalog. For 129 this gives 128 + 4 channels. Enter any actual channel rating, such as 10, 36, 256 or 320, to model identical recorders. With an incoming budget per recorder, usable inputs are the smaller of rated channels and the whole number of peak camera streams fitting the budget. Enter the lowest applicable incoming and recording limit after allowing for enabled AI features, extra streams and headroom. At 4 Mbps peak, 400 Mbps fits 100 streams even on a 128-channel recorder. The planner shows two identical units for 128 cameras, with 72 spare bandwidth-qualified inputs across the pair. Compare [the actual models](recorder-options.md) and verify drive bays, usable disk, PoE, outgoing throughput and playback limits separately.

The analytics groups balance the active cameras across hosts. The default of at most 16 per host is a budgeting scenario. Lower it to a proven safe count for the actual hardware. 128 cameras at a limit of 16 yield eight hosts. This does not demonstrate a 128-camera deployment. The production archive connector targets a single compatible recorder per installation. Multi-recorder control and a unified cross-site event index are outside these calculator results. With explicit RTSP, retain a unique global camera ID and channel, and set the recorder-local path in the source URL. The renderer has regression tests through 425 generated cameras. The decoder trial went up to 16 concurrent synthetic feeds.

## Run the calculator

The calculator uses Python's standard library and makes no changes to cameras, disks or services.

```bash
python3 scripts/plan_site.py --cameras 4 --bitrate-mbps 2 --retention-days 7
python3 scripts/plan_site.py --cameras 8 --mode motion --duty-factor 0.25 \
  --retention-days 7 --event-days 30 --event-duty-factor 0.05 --json
python3 scripts/plan_site.py --cameras 16 --reuse-nvr --retention-days 14 \
  --event-days 30 --event-duty-factor 0.05 --nvr-available-tb 8 \
  --available-tb 0.5 --compute-inr 35000 --storage-inr-per-tb 5000 \
  --fixed-overhead-inr 15000 --json
python3 -m unittest discover -s scripts -p 'test_plan_site.py' -v
```

`--bitrate-mbps` is the average recording video bitrate **per camera**, measured in decimal Mbps. For heterogeneous cameras, use their summed bitrate divided by their count. Separate site plans are needed when cameras have different retention policies. Measure busy daytime, night noise and rain, because their bitrates and activity can differ.

`--duty-factor` is the fraction of footage retained in motion mode. `--event-duty-factor` is the retained event fraction including pre/post capture. These are time fractions between zero and one, and must be measured from footage. They do not estimate detector utilization. A busy road may retain nearly all footage.

Without NVR reuse, `--retention-days` applies to the selected `--mode`. `--event-days` adds event retention beyond that horizon. Overlapping policies count footage once, assuming events are a subset of the base retained footage. In motion mode the event duty factor therefore cannot exceed the motion duty factor when both policies overlap. In events mode, the longer of the two horizons applies to the same event fraction.

With `--reuse-nvr`, the NVR holds continuous footage for `--retention-days` and the edge appliance holds only events for `--event-days`. The mode argument does not change that NVR recording assumption. Existing allocated capacity can be supplied independently for each device. Unknown NVR disk capacity is budgeted as entirely additional storage. This does not authorize formatting or altering its disks.

## Capacity calculation

```text
continuous decimal TB/day = cameras × bitrate_Mbps × 0.0108
raw TB = continuous TB/day × retained equivalent days
required capacity TB = raw TB / (1 - free_fraction)
```

The default `free_fraction` is 0.20. This is a planning allowance. Required capacity excludes audio, snapshots, exports, databases, filesystem overhead and bitrate peaks. Round upward to whole supported drives and include those extra workloads. This is video storage capacity, with no redundancy allowance.

At 2Mbps per camera and seven days of continuous video, the following requirements include the 20% free-space allowance.

| Cameras | Raw video TB | Required decimal TB | Initial compute candidate |
| --- | --- | --- | --- |
| 2 | 0.302 | 0.378 | Intel N100/N150 or refurbished Intel i5, 8–16GB RAM |
| 4 | 0.605 | 0.756 | Same, test simultaneous activity |
| 8 | 1.210 | 1.512 | Intel i5 with iGPU and 16GB, test N100 separately |
| 16 | 2.419 | 3.024 | Intel i5/Core Ultra, 16–32GB, evaluate dedicated detector |

Double the capacity at 4Mbps. Multiply by 30/7 for thirty days. A 512GB operating-system SSD should not be sold as sufficient seven-day storage for four cameras at these settings.

The compute rows are provisional engineering candidates. Frigate's guidance distinguishes low activity, overlapping activity and highly active scenes. Its N100 example supports several 1080p cameras with low to medium activity. Frigate supports Intel OpenVINO, Hailo including Pi 5 with a HAT, and NVIDIA detectors. Coral remains supported but is discouraged for most new installations. [Hardware guidance](https://docs.frigate.video/frigate/hardware/), [installation planning](https://docs.frigate.video/frigate/planning_setup/).

## Reduce resource use without losing the required footage

Use the camera's low-resolution substream for detection and its main stream for recording. Start with 5 detection fps, matching stream aspect ratios and a scene-appropriate detection resolution. Frigate recommends 15fps for recording. Validate small distant objects before reducing resolution. [Camera setup](https://docs.frigate.video/frigate/camera_setup/).

Enable hardware video decoding and verify its logs. Match Intel VAAPI/QSV presets to the actual processor and codec. Detection acceleration and video decoding are separate resource demands. [Video decoding](https://docs.frigate.video/configuration/hardware_acceleration_video/).

Use zones and explicit tracked objects that match the customer requirement. Measure event recall and false alerts on the same footage after every change. Continuous, motion and alert retention trade storage against available footage. Current recording configuration uses `record.continuous.days` and `record.motion.days`. Check the installed version before applying examples. [Recording configuration](https://docs.frigate.video/configuration/record/).

The latest verified stable release was [Frigate v0.18.4](https://github.com/blakeblackshear/frigate/releases/tag/v0.18.4), published 6 December 2026. Recheck releases when deploying.

## Existing NVRs and camera compatibility

Reuse existing continuous recording when the customer already has a working NVR and storage. Check per-channel RTSP access, substream availability, codecs, authentication, simultaneous client limits, timestamp accuracy, retention and clip export. Analog cameras require a DVR/NVR that exposes usable IP streams. A cloud-only camera cannot be assumed compatible. Test loss of internet and loss of edge connectivity while confirming that NVR recording continues.

Keep live-view and mobile compatibility in the acceptance test. Frigate already supports a PWA for desktop, Android and iOS 16.4+. Web push needs authenticated HTTPS access and connectivity to browser push services. Test an actual installed iPhone Home Screen app before promising notification delivery. [PWA installation](https://docs.frigate.video/configuration/pwa/), [notifications](https://docs.frigate.video/configuration/notifications/).

## India pricing and customer quotations

Observed online listings provide price bounds. Availability, warranty, delivery to Varanasi and final invoices need a current supplier quotation.

| Item | Observed INR | Qualification |
| --- | --- | --- |
| Refurbished OptiPlex 3060 SFF, i5-8500, 8GB/256GB | 14,499 | Seller quotation and stock confirmation required |
| Alternative OptiPlex 3060, 8GB/256GB | 17,999 | Limited advertised stock |
| SkullSaints N100 barebone | 18,999 | RAM/storage excluded |
| Same N100, 16GB/512GB | 32,999 | Variant unavailable when checked |
| WD Purple 2TB | 11,999 | Retail price varies |
| WD Purple 4TB | About 17,500–21,180 | Retailer variation |

Sources are [TechDomine](https://techdomine.in/product/dell-optiplex-3060-sff-core-i5-8th-gen-8gb-ram-256gb-ssd), [Yuva Computers](https://www.yuvacomputers.in/product/dell-optiplex-3060-core-i5-8th-gen-8gb-256gb), [N100 bundle variants](https://www.electroniksindia.com/products/shadow-by-skullsaints-mini-pc-12th-gen-intel-n100-4k-hdmi-dual-display-dual-band-wifi-bluetooth-4-2-micro-sd-card-support-large-cooling-fan), [WD Purple 2TB](https://mdcomputers.in/product/wd-purple-2tb-hard-drive-wd23purz), [WD Purple 4TB](https://mdcomputers.in/product/wd-purple-4tb-hard-drive-wd43purz), and [Nexa HDD listings](https://www.nexacctv.com/collections/hdds).

Compute allowances are per host at the largest balanced group size. Use INR 17,999 up to four cameras, INR 22,999 up to eight and INR 35,000 for nine through sixteen. Larger groups require a custom quote. An explicit `--compute-inr` is the total across the site. Only the first allowance has the cited complete refurbished-PC price as a reference. The other allowances are estimates. The default INR 5,000/TB is a planning estimate. Set `--compute-inr` and `--storage-inr-per-tb` from actual quotes. Storage costs apply only to calculated capacity exceeding the existing allocations. Disk sizes and enclosure costs make real quotes nonlinear.

Fixed overhead is **excluded by default**. Supply `--fixed-overhead-inr` for cameras, PoE switch, cabling, UPS, drive enclosure, installation, support and applicable taxes. A single allowance should reflect the customer's actual inventory. Operating electricity, internet, replacement stock and service margin need a separate commercial calculation. Do not present the calculator's total as a complete installed selling price.

## Pilot acceptance

Run three passes on each camera-count profile. First establish a baseline using the real substreams and recording settings. Then change one setting at a time while replaying the same day/night/rain and busy-scene clips. Finally test the proposed customer configuration with all cameras active, remote viewing and the chosen retention policy.

Record event recall, false alerts, detector latency, detection queues, skipped frames, CPU/RAM, thermals, wall power, actual daily disk usage and mobile playback/notifications. Include reconnect and reboot recovery. Agree measurable customer targets before selling a tier. A 16-camera idle demonstration does not establish busy-site capacity.
