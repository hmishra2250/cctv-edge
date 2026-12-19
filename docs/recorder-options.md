# Recorder engineering constraints for Indian installations

Researched 20 December 2026 from official PRAMA India, CP PLUS and Sparsh
product pages. These are manufacturer specification examples, not a stock,
price, lifecycle, procurement certification or measured-throughput assessment.
Exact hardware revision, firmware, approved HDD list and enabled analytics must
be confirmed for the unit being installed. Public pages generally do not give
a specification revision date. No sales-volume inference is made here.

## Direct findings

Size the recording channels, incoming throughput, recording throughput,
outgoing throughput, local decoder, playback service, disk capacity and camera
power separately. The examples below show that these limits do not scale
together. A recorder accepting 16 cameras need not decode 16 main streams at
once, and a recorder with 24 disk bays need not provide a usable local HDMI
viewer. Relevant distinctions are explicitly documented in the linked
manufacturer specifications.

## Official product examples

Mbps means megabits per second. TB is the manufacturer's nominal disk capacity,
not RAID capacity or available recording space. Where no PoE specification is
listed, the quotation must budget an external power arrangement unless the
exact supplied variant documents otherwise.

| Manufacturer and exact model | IP inputs | Incoming / outgoing Mbps | Internal disks, maximum per disk | PoE evidence | Decode / playback constraint |
| --- | ---: | --- | --- | --- | --- |
| [PRAMA PT-NR2A04-Q1](https://www.pramaindia.in/product/pt-nr2a04-q1/) | 4 | 40 / 80 | 1 SATA, 6 TB | Not listed | 1×8 MP or 4×1080p decode; 4-channel synchronous playback. A two-camera installation can use two of these four inputs. |
| [CP PLUS CP-UNR-4K2041-4PG](https://cpplusworld.com/cp-unr-4k2041-4pg) | 4 | 80 / 60; recording 80 | 1 SATA, 20 TB, temperature dependent | 4×100 Mbps af/at; 36 W total; 25.5 W maximum per port | Up to 4-channel playback; AI enabled decode 4×2 MP@30, or 1×8 MP@30. Single 100 Mbps uplink. |
| [PRAMA PT-NR2A08-Q1](https://www.pramaindia.in/product/pt-nr2a08-q1/) | 8 | 80 / 80 | 1 SATA, 6 TB | Not listed | 1×8 MP or 4×1080p decode; 8-channel synchronous playback. |
| [PRAMA PT-NR2A16-Q1](https://www.pramaindia.in/product/pt-nr2a16-q1/) | 16 | 160 / 80 | 1 SATA, 6 TB | Not listed | Same 1×8 MP or 4×1080p decoder; 16-channel synchronous playback. |
| [PRAMA PT-NRAS2A32-K2](https://www.pramaindia.in/product/pt-nras2a32-k2/) | 32 | 256 / 160 | 2 SATA, 10 TB each | Not listed | AI off 12×1080p@30 or 3×8 MP@30; AI on 8×1080p@30 or 2×8 MP@30. Synchronous playback 16 channels. |
| [CP PLUS CP-UNR-4K5644-FI](https://cpplusworld.com/cp-unr-4k5644-fi) | 64 | AI off 384 / 384; AI on 200 / 200; recording follows same limits | 4 SATA, 20 TB each, temperature dependent | Not listed | AI off 32×1080p@30 or 8×8 MP@30; AI on 24×1080p@30 or 6×8 MP@30. Multi-channel entry says up to 16. Two gigabit Ethernet ports. |
| [PRAMA PT-NR3A128-I16](https://www.pramaindia.in/product/pt-nr3a128-i16/) | 128 | 400 / 400 | 16 hot-plug SATA, 20 TB each | Not listed | 32×2 MP@30 or 8×8 MP@30 decode; synchronous playback 16 channels. Two gigabit ports, redundant PSU and RAID 0/1/5/6/10. |
| [CP PLUS CP-UVS-G24R-J](https://cpplusworld.com/cp-uvs-g24r-j) | 256 | 512 / 512; recording 512 | 24 hot-swap SATA/SAS, 20 TB each; enterprise CMR | Not listed | ONVIF direct-storage playback 16 channels / 64 Mbps; proprietary direct-storage playback 16 / 32 Mbps. HDMI is debug-only. Dual controller and redundant PSU. |
| [CP PLUS CP-UVS-6247R-V2](https://cpplusworld.com/cp-uvs-6247r-v2) | 320 | 800 / 800; recording 800 | 24 hot-swap SATA, 20 TB each; enterprise CMR | Not listed | Direct-storage table says 32 playback channels / 64 Mbps; separate multi-channel row says 16. HDMI is debug-only. Single controller, redundant PSU. |
| [CP PLUS CP-UVS-6487R-V2](https://cpplusworld.com/cp-uvs-6487r-v2) | 320 | 800 / 800; recording 800 | 48 hot-swap SATA, 18 TB each; enterprise CMR | Not listed | Same 32-channel / 64 Mbps direct-storage versus 16-channel playback discrepancy; debug-only HDMI. Single controller, redundant PSU. |

## Consequences for the planner

**Channel count is a ceiling, not a complete specification.** For equal camera
bitrates, aggregate video ingress is `camera_count × bitrate_Mbps`. Add any
separately ingested substreams and audio when present, and measure burst rates
and protocol overhead. Do not assume the headline ceiling is an acceptable
normal operating target. These are arithmetic examples, not measured loads.

| Example load | Video alone | Published constraint and implication |
| --- | ---: | --- |
| 64 cameras × 4 Mbps | 256 Mbps | Fits the CP-UNR-4K5644-FI's 384 Mbps AI-off ceiling but exceeds its 200 Mbps AI-on ceiling. |
| 128 cameras × 4 Mbps | 512 Mbps | Exceeds PT-NR3A128-I16's 400 Mbps incoming limit. |
| 256 cameras × 2 Mbps | 512 Mbps | Exactly reaches CP-UVS-G24R-J's incoming/recording limit, leaving no allowance for additional load. |
| 320 cameras × 4 Mbps | 1,280 Mbps | Exceeds the 800 Mbps ceiling of both listed 320-channel storage models. |

The limits in these examples come from the corresponding official product
rows above. The ratios demonstrate why an installer must enter actual
bitrate and enabled analytics, rather than select solely by camera count.

**Retention can force a different chassis even for a small site.** For
continuous recording, payload in decimal TB is
`cameras × Mbps × days × 0.0108`. With 20% free-space reserve, required nominal
capacity before RAID is `payload / 0.8`. At 2 Mbps per camera and 14 days,
2/4/8/16 cameras require respectively 0.756/1.512/3.024/6.048 TB. These figures
exclude audio, metadata, indexes, filesystem overhead, extra streams and any
separate event-copy storage.

Thus the 16-camera example slightly exceeds the documented 6 TB single-disk
limit of [PT-NR2A16-Q1](https://www.pramaindia.in/product/pt-nr2a16-q1/).
Installing an 8 TB disk is not a supported answer without an updated exact-unit
compatibility statement. Reducing reserved space or retention changes the
quoted service and should remain explicit. Existing NVR capacity can satisfy
continuous retention while the edge machine stores event clips separately,
provided the existing recorder's disk limit and actual retention are verified.

**Drive bays do not equal usable disk capacity.** For an illustrative array of
equal approved disks, RAID 1 with two disks exposes approximately one disk's
capacity, RAID 5 exposes `(disks − 1) × disk_capacity`, and RAID 6 exposes
`(disks − 2) × disk_capacity`, before filesystem overhead and reserves. Hot
spares also consume bays without adding normal recording capacity. Only use a
RAID level documented for the exact recorder. The
[PRAMA 128-channel model](https://www.pramaindia.in/product/pt-nr3a128-i16/)
and [CP enterprise storage model](https://cpplusworld.com/cp-uvs-g24r-j)
explicitly list supported levels. No RAID capability is assumed for the
single-bay models or the listed CP four-bay 64-channel unit.

**PoE ports do not imply a sufficient total power budget.** The
[CP four-port model](https://cpplusworld.com/cp-unr-4k2041-4pg) allows 25.5 W
on a port but only 36 W across all ports. Four hypothetical cameras requiring
12 W each need 48 W and therefore exceed that total despite using only four
ports. Budget each actual camera's worst-case IR, heater and PTZ draw plus
cabling loss against the supplied variant's limits. Separate switch PoE
capacity, switch uplink and recorder ingress remain distinct checks.

## Playback, codecs and integration

Existing coax sites need separate input and encoding checks. For example,
[CP-UVR-0804K4-I3-V3](https://cpplusworld.com/cp-uvr-0804k4-i3-v3)
has eight analog BNC inputs plus four default IP inputs, expandable to twelve
IP inputs by converting analog channels. Expansion beyond the existing IP
allocation disables IVS/SMD/face AI. It lists 64 Mbps IP incoming/recording/
outgoing, four SATA bays up to 16 TB each, and a 100 Mbps uplink. Its analog
recording table limits 1080p to 15 fps and full 5 MP to four channels at up to
6 fps in 5 MP mode. Accepting a higher-rate input is therefore different from
recording that rate. An IP-only NVR input count does not establish coax-camera
compatibility.

The PRAMA Q1 examples support H.264/H.265 and their listed smart variants,
whereas the 128-channel model's decoding table explicitly lists H.264/H.265.
The CP models list combinations of H.264/H.265, smart codecs and MJPEG. Use the
exact linked specification, actual camera output and actual client decode
support. A published codec list does not establish that every smart-codec
combination works across vendors. A live-view grid count is not proof of
full-resolution decoding for every tile. See the
[8-channel PRAMA decoder specification](https://www.pramaindia.in/product/pt-nr2a08-q1/)
for an explicit 8-channel playback versus 4×1080p decode distinction.

ONVIF claims must also be matched to the actual model and firmware. For
example, the official
[PT-NR2A08-Q1 ONVIF declaration](https://www.onvif.org/member-tools/wp-content/uploads/sites/2/2021/12/ONVIF_DoC_PT-NR2A08-Q1_V4.40.506-build-211130_2021-12-13_14h17m12s.pdf)
identifies firmware `V4.40.506 build 211130` and states that conformance applies
to the identified device. It is not evidence that an arbitrary current camera,
recorder firmware or proprietary AI event integrates correctly. Validate
recording, substreams, timestamps, playback, export and event delivery with the
actual pair.

The enterprise CP storage pages distinguish direct-storage performance from
iSCSI/IP-SAN performance. Their advertised camera-input ceilings do not by
themselves establish a VMS workload limit. For example,
[CP-UVS-6247R-V2](https://cpplusworld.com/cp-uvs-6247r-v2) separately lists
280×2 Mbps writes at a 64 KB VMS I/O size and 400×2 Mbps at 512 KB. Those are
mode-specific vendor figures, not extra direct-camera licenses or evidence
that this project's workload reaches them.

## Important ambiguity flags

- [PRAMA PT-NR2A04-Q1](https://www.pramaindia.in/product/pt-nr2a04-q1/)
  has a copied feature bullet saying eight cameras, while its title and input
  table say four. Treat it as four and confirm the shipped SKU.
- [PRAMA PT-NR3A128-I16](https://www.pramaindia.in/product/pt-nr3a128-i16/)
  has a feature-summary versus decoder-table discrepancy at the 4-channel
  high-resolution tier. This document uses only their common 8×8 MP and
  32×2 MP decoder tiers.
- Both [24-bay](https://cpplusworld.com/cp-uvs-6247r-v2) and
  [48-bay](https://cpplusworld.com/cp-uvs-6487r-v2) CP 320-input pages list
  32-channel direct-storage playback and a separate 16-channel playback
  maximum. Do not promise 32 independent simultaneous viewer sessions from
  those tables. Require the vendor's exact-mode explanation.
- The 48-bay page lists 18 TB per disk, while the 24-bay version lists 20 TB.
  Do not copy disk limits across a product family.
- [Sparsh Onelink-PC Cube](https://sparshsecuritech.com/products/advanced-intelligence-products/onelink-pc-cube)
  advertises 256-channel input, 480 Mbps bandwidth and management of four
  NVRs. Its public page does not establish disk bays, per-drive limits,
  recording throughput or full-resolution decoder capacity. It is evidence
  for central management, not a substitute specification for a 256-camera
  recording appliance.

## Reusable acceptance record

For each existing or proposed recorder, retain its exact model/revision and
firmware, channel allocation, per-camera main/substream bitrates and audio,
AI mode, incoming/recording/outgoing limits, required simultaneous playback,
codec and frame-rate tiers, disk model/firmware and maximum supported size,
populated bays, RAID/spares, free recording capacity, PoE budget and camera
maximum draw, switch uplinks and measured retention. Treat undocumented fields
as unresolved. Manufacturer specifications are ceilings to check against;
actual site acceptance still needs sustained recording and playback evidence.
