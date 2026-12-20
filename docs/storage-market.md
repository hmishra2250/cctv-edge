# Storage requirements and recorder costs

Researched on 20 December 2026 for Indian installations. Manufacturer specifications and retail observations support the constraints below. Capacity tables and savings are calculated examples. None is a measured Varanasi installation or a delivery quotation. The research extends [recorder constraints](recorder-options.md) and [dated retail evidence](india-prices.md).

Storage changes with each camera's recorded bitrate, recording hours, retention, audio and retained events. Compute savings from a smaller detector or lower detection FPS do not automatically reduce recorded video. Frigate [copies the recording stream without re-encoding](https://docs.frigate.video/configuration/record/). Change the camera's recording settings or retained recording policy to change this volume. Check identification detail on the exported recording before reducing quality.

## Capacity for any camera count

For unequal cameras, sum their individual requirements. Use average recorded bitrate for retention and peak bitrate for bandwidth. Decimal GB/TB are used throughout.

```text
Daily payload GB = sum(recorded Mbps × recorded hours per day × 0.45)
Video payload TB = daily payload GB × retained days / 1,000
Nominal recording volume TB = payload TB / (1 − reserved fraction)
```

This model excludes audio unless included in the measured bitrate, metadata, filesystem overhead, exports, an extra copy and RAID overhead. Reserve 20% in these examples as a planning assumption. A different reserve changes the service offered. VBR settings do not establish the average written bytes. Measure them through daylight, traffic, darkness and infrared transitions. The [HiLook NVR manual for V4.85.010](https://assets.hikvision.com/prd/normal/all/doc/m000141869/UD46233B_HiLook_Network-Video-Recorder_User-Manual_V4.85.010_20260415.pdf#page=92) describes scene-dependent VBR behavior.

The following calculated nominal capacity assumes **2 Mbps per camera, continuous recording and 20% free space**, before the exclusions above. It applies equally to a non-power-of-two count such as five or 24. Multiply the capacity columns by two for 4 Mbps. The final column is annual payload writes before playback or other reads.

| Cameras | 7 days, TB | 14 days, TB | 30 days, TB | Annual writes, TB |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.189 | 0.378 | 0.810 | 7.884 |
| 2 | 0.378 | 0.756 | 1.620 | 15.768 |
| 4 | 0.756 | 1.512 | 3.240 | 31.536 |
| 5 | 0.945 | 1.890 | 4.050 | 39.420 |
| 8 | 1.512 | 3.024 | 6.480 | 63.072 |
| 16 | 3.024 | 6.048 | 12.960 | 126.144 |
| 24 | 4.536 | 9.072 | 19.440 | 189.216 |
| 32 | 6.048 | 12.096 | 25.920 | 252.288 |
| 64 | 12.096 | 24.192 | 51.840 | 504.576 |
| 128 | 24.192 | 48.384 | 103.680 | 1,009.152 |

## The disk also needs an adequate workload rating

The official [WD44PURZ product specification](https://www.westerndigital.com/products/internal-drives/wd-purple-sata-hdd?sku=WD44PURZ) gives a **180 TB/year** workload rating, CMR recording and a 3.5-inch SATA form factor. WD defines workload as user data transferred **to or from** a disk, annualized using power-on hours. Recording writes, playback reads and export reads all consume that budget. A capacity or advertised camera ceiling alone does not prove suitability.

At continuous operation, calculated payload writes are `aggregate average Mbps × 3.942 TB/year`. Thus 24 cameras at 2 Mbps write 189.216 TB/year, already above 180 TB/year on one disk. Thirty-two write 252.288 TB/year. Sixteen write 126.144 TB/year, leaving 53.856 TB/year before that rating for reads and other transfers. These figures are workload checks, not predictions of failure or a guaranteed service life. A recorder that writes disks sequentially may put a different annual load on each drive than one that distributes cameras across disk groups. Verify actual allocation. RAID parity, replication, scrubbing and rebuilds add physical disk work.

Reducing retention alone leaves continuous annual writes unchanged. Select approved disks with adequate capacity and workload, or distribute the load using documented recorder behavior. Do not infer RAID or parallel disk allocation from bay count. See the exact recorder's supported disk groups and array modes.

## Recorder constraints can force a larger purchase

These are manufacturer ceilings. Allow measured workload headroom and verify the supplied revision and approved disk list.

| Exact recorder | Storage and traffic constraints | Consequence for the examples |
| --- | --- | --- |
| [CP PLUS CP-UNR-108F1](https://cpplusworld.com/cp-unr-108f1) | 8 IP channels, one SATA bay up to 8 TB, 80 Mbps incoming/recording and 60 Mbps forwarding, 100 Mbps Ethernet | Eight cameras at 2 Mbps for 30 days require 6.48 TB nominal before extras. A compatible 8 TB disk can fit the capacity arithmetic. One 4 TB disk cannot. |
| [PRAMA PT-NR2A16-Q1](https://www.pramaindia.in/product/pt-nr2a16-q1/) | 16 channels, one SATA bay up to 6 TB, 160 Mbps incoming and 80 Mbps outgoing | Sixteen cameras at 2 Mbps for 14 days need 6.048 TB before extras. The published disk ceiling misses this requirement. |
| [PRAMA PT-NRAS2A32-K2](https://www.pramaindia.in/product/pt-nras2a32-k2/) | 32 channels, two SATA bays up to 10 TB each, 256 Mbps incoming and 160 Mbps outgoing | Thirty-two cameras at 2 Mbps for 30 days need 25.92 TB before extras, above the 20 TB aggregate bay capacity. No RAID capacity is assumed. |
| [CP PLUS CP-UNR-4K5644-FI](https://cpplusworld.com/cp-unr-4k5644-fi) | 64 channels, four bays up to 20 TB each with temperature caveat, 384 Mbps incoming/recording/outgoing with AI off, 200 Mbps with AI on | Sixty-four cameras at 4 Mbps produce 256 Mbps before extra traffic, above the AI-on limit. Storage at that bitrate for 30 days needs 103.68 TB nominal, above 80 TB before any RAID overhead. |

For 128 cameras at 2 Mbps and 30 days, 103.68 TB is the nominal volume required before extra storage and redundancy. This is a multi-disk system or several recorders. It is independent of whether a separate analytics device can process all the substreams. The [larger-recorder comparison](recorder-options.md) documents 128–320-input specifications and their bandwidth/playback limits.

## Retail observations and five-camera purchase decisions

These offers were rechecked on 20 December 2026. Amounts include tax where stated. Delivery to a Varanasi postcode, exact revision, disk compatibility and final quantity availability remain unverified.

| Item | Displayed INR | Evidence and limitations |
| --- | ---: | --- |
| CP-UNR-108F1 diskless recorder | ₹5,829 | [FGTech](https://fgtechstore.com/product/cp-unr-108f1/) says tax included and 53 in stock. Its displayed dispatch estimate predates this check. Confirm delivery timing. |
| WD Purple WD23PURZ 2 TB | ₹11,999 | [MDComputers](https://mdcomputers.in/product/wd-purple-2tb-hard-drive-wd23purz) says in stock and all taxes included. Delivery depends on postcode. |
| WD Purple WD44PURZ 4 TB | ₹17,490 | [MDComputers](https://mdcomputers.in/product/wd-purple-4tb-hard-drive-wd44purz) says in stock and all taxes included. This price was also visible on the 2 TB page's related-product offer. |

At five cameras × 2 Mbps, the calculated recording volume is **108 GB/day**. Fourteen days need 1.512 TB payload, or 1.89 TB nominal with the reserve. A 2 TB drive leaves just **88 GB** of extra payload before reaching the 20% free-space boundary. A sustained average over approximately 2.116 Mbps per camera consumes that room even before metadata/audio.

| Recording hardware purchased | Calculated component cost | Suitability condition |
| --- | ---: | --- |
| Reuse sufficient recorder and disk | ₹0 | Verify channels, playback, disk health and actual retained footage. |
| New 8-input NVR and 2 TB disk | ₹17,828 | Fits the five-camera 14-day arithmetic with little extra room. |
| New 8-input NVR and 4 TB disk | ₹23,319 | More headroom for that 14-day example. Five-camera 30-day requirement is 4.05 TB nominal, so 4 TB still misses it. |
| Existing compatible recorder, replace 2 TB with 4 TB | ₹17,490 disk purchase | Capacity rises by 2 TB nominal, and the removed disk needs its own data handling. |

These totals cover only the listed new recorder/disk. Cameras, compute, switches, power, cable, UPS, installation, support and margin are excluded. No local wholesale or installed-market average is inferred. Existing coaxial DVRs require a separate compatibility assessment. A larger disk cannot overcome an undocumented recorder limit.

## Recording policy can produce larger savings than changing compute

Frigate supports continuous, motion and event retention and shares overlapping recording segments between tracked events. Its current [recording documentation](https://docs.frigate.video/configuration/record/) explains these policies. Match the configuration syntax to the deployed release before changing it.

For a calculated example, eight cameras at 2 Mbps generate 0.1728 TB/day. Keeping all footage for seven days plus a measured **20% union of retained time** for days 8–30 requires `0.1728 × (7 + 23 × 0.2) = 2.00448 TB` of payload, or **2.5056 TB nominal** with the reserve. Thirty continuous days require 6.48 TB nominal. The reduction is **61.3%** in this hypothetical activity pattern. Count the union of padded recording segments, including pre/post capture. Counting each overlapping event's duration separately overstates retained time. Busy streets, trees, rain and infrared transitions can make the retained fraction much higher.

Three candidate offerings follow from this evidence. Reuse sufficient NVR retention and add analytics with separately budgeted clips. Offer continuous retention when complete history is required. Offer a stated combination of short continuous history and longer selected history when the customer accepts that coverage. Retention is part of the product specification. Preserve the agreed coverage when comparing prices.

Budget exports separately. Frigate [exports](https://docs.frigate.video/usage/exports/) persist outside recording retention, so repeated exports can keep growing after normal footage expires. On small devices, also account for the recording RAM cache and shared memory independently. The [installation guide](https://docs.frigate.video/frigate/installation/) describes `/tmp/cache` and frame-buffer requirements. A disk with free space does not establish that these RAM areas are large enough.

## Data required for a customer quote

Collect per-camera average and peak main/substream bytes, audio, frame rate, codec, schedule and required retained history. Record the installed disk models, recorder revision/firmware, compatible disk capacity, bay allocation, actual oldest playable recording, free space, write/read workload and simultaneous playback requirement. Keep exceptional exports and a second copy as explicit storage items. Validate through a representative day/night recording cycle, controlled power recovery and sample clip exports. These measurements determine the least-cost valid recording configuration. No public sales data retrieved here establishes the most common Varanasi camera count, and no supplier was contacted.
