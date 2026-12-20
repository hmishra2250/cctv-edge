# Wiring, PoE and site setup

Research checked on 20 December 2026. Specifications below come from manufacturer documents. Prices are observed Indian retailer listings, with stock and tax uncertainty stated. Worked layouts are engineering estimates awaiting a site survey and measured loads. They do not certify camera capacity on any computer.

The lowest installed cost often comes from retaining working camera wiring and the existing recorder, then adding analytics using substreams. For a new IP installation, use a star from each camera to a nearby PoE switch. Connect those switches to the recorder and analytics host through adequately sized uplinks. Design recording, power and network recovery together.

## What can save resources while retaining the source video

| Change | Effect on the archived picture | Validation |
| --- | --- | --- |
| Packet-copy the camera main stream into recording and restreaming | Preserves encoded video payload while containers and timestamps can change | Confirm the selected camera, resolution, codec, timestamps, retained duration and decoded playback |
| Share an upstream camera session through a local restream | Consumers receive the source stream without a second encoder | Count sessions on each link and test concurrent recording and viewing |
| Run detection on an existing substream | Main recording can retain its quality, but analytics sees less detail | Compare event recall and small-object recall against the main stream |
| Stop hidden browser video and unnecessary polling | No change to the archive | Confirm recording and alerts continue independently |
| Change codec, bitrate, resolution, frame rate or retention | Can change detail, timing coverage, compatibility or available evidence | Treat as a separate quality experiment with representative day/night scenes |

Frigate documents direct copying in its RTSP restream and sharing one camera connection between consumers. Its stream is unannotated. This supports avoiding repeated video encoding where the consumers accept the source codec. [Frigate restream documentation](https://docs.frigate.video/configuration/restream/)

A cheaper cable or switch does not itself reduce pixel detail when packets arrive correctly. Insufficient bandwidth, voltage drop and intermittent connectors can cause gaps, disconnects and missing events. Measure those failures separately from image quality.

## Copper cable and distance

For ordinary structured copper Ethernet, plan a maximum 90 m permanent link and 100 m complete channel including patch cords. Survey the actual route around walls and risers. Leave service loops within the channel budget. High temperatures can require shorter cabling, especially in crowded bundles. [Fluke link models](https://www.flukenetworks.com/blog/cabling-chronicles/channel-permanent-link-patch-cords-mptl-e2e-oh-my), [temperature effects](https://ko.flukenetworks.com/knowledge-base/applicationstandards-articles-copper/temperature-and-its-affect-cabling)

Specify a traceable solid bare-copper Cat5e or Cat6 product, its conductor gauge, jacket and exact part number. Existing certified Cat5e can carry gigabit Ethernet. New Cat6 provides a useful common installation specification, but changing a functioning cable solely for the category label creates no picture-quality gain. Match plugs and keystones to conductor type and gauge. The D-Link NCB-C6UGRYR-305 family is documented as 23 AWG solid cable, with separate PVC and LSZH variants. Regional suffixes can identify a different cable. [D-Link specification](https://dlink-me.com/pdf/NCB-C6UXXXR-305.pdf)

Reject copper-clad aluminium for a new PoE design. Fluke explains its higher resistance, heating and reduced delivered voltage. A continuity tester alone cannot establish category performance or PoE resistance balance. Require a cable certification report or a proportionate documented test of the purchased runs. This criterion supports reliable PoE purchasing. Fluke's discussion of US electrical law does not establish Indian legal requirements. [Fluke CCA application note](https://www.flukenetworks.com/content/application-note-copper-clad-aluminum-cables)

For a long building-to-building route, obtain a fiber uplink quotation with compatible optics, local PoE power and protected enclosures at both ends. Fiber does not deliver camera power. Include all remote switches in the backup-power plan.

Some switches offer extended copper reach with reduced speed. TP-Link's TL-SG1005P guidance shows 10 Mbps in extend mode and up to 250 m under stated conditions. Supported ports depend on the hardware revision and its label. A main stream near 8 Mbps plus audio, a substream and protocol overhead can exhaust this link. Use measured peak traffic and test the entire cable before adopting this as a saving. [TP-Link extend-mode guidance](https://www.tp-link.com/tr/document/48986/)

## PoE purchasing and power budget

Use camera maximum demand with IR illuminators, heaters, PTZ motion and accessories enabled. Check both the individual port limit and the total switch budget. Camera input watts and switch output watts differ because cable loss consumes power. Use the switch's negotiated allocation or a measured worst-case output where available. Keep an explicit reserve. A 20% reserve below is a planning choice.

| Switch example | Manufacturer rating | Procurement trap |
| --- | --- | --- |
| TL-SG1005P, recent revision | Four gigabit PoE+ ports, 65 W total, up to 30 W per port | Older seller listings describe 56 W and 802.3af. Check revision, adapter and exact official datasheet |
| TL-SG1218MPE, current India page and v5 document | Sixteen gigabit PoE+ ports, 250 W total, two combo SFP uplinks | Old India v1 page specifies 192 W. Combo copper/SFP ports share interfaces. Current official material shows fans despite a retailer calling it fanless |

Sources are the [TL-SG1005P v6 datasheet](https://static.tp-link.com/upload/product-overview/2026/202606/20260612/TL-SG1005P%28UN%296.0_datasheet.pdf), [current TL-SG1218MPE India page](https://www.tp-link.com/in/business-networking/easy-smart-switch/tl-sg1218mpe/), [v5 datasheet](https://static.tp-link.com/upload/product-overview/2026/202605/20260526/TL-SG1218MPE%28UN%295.0_datasheet.pdf) and [old v1 page](https://www.tp-link.com/in/business-networking/easy-smart-switch/tl-sg1218mpe/v1/?app=t).

For example, sixteen cameras allocated 12 W each at switch output require 192 W. Keeping 20% of the switch budget unused requires 192 / 0.8 = 240 W. A 250 W revision fits this assumption. A 192 W revision does not provide that reserve. PTZ cameras needing more than a PoE+ port can supply require a matching power design. Switching capacity and PoE watts are independent limits.

## Worked layouts for 4, 16 and 64 cameras

These examples assume 4 Mbps average main video, 6 Mbps peak main video, 64 kbps audio and a 0.3 Mbps analytics substream. Each access uplink carries one main session and one substream per camera. Traffic figures are payload estimates. Provisioned peak adds 25% allowance. Add playback, extra sessions, exports and other traffic separately.

| Cameras | Access layout | Average payload Mbps | Peak with allowance Mbps | PoE budget needed at assumed 10 W per camera, with 20% reserve |
| ---: | --- | ---: | ---: | ---: |
| 4 | One four-port PoE switch, separate uplink to router/core | 17.456 | 31.82 | 50 W |
| 16 | One sixteen-port PoE switch and gigabit uplink | 69.824 | 127.28 | 200 W |
| 64 | Four sixteen-port access switches with individual gigabit uplinks to a core | 279.296 site total | 509.12 site total | 800 W total, 200 W in each access switch |

The assumed 10 W is a switch-output allocation including cable losses, to be replaced by real values. Replace it with the specific camera and cable measurement. Spare ports may require buying the next size up. A four-port PoE switch with one uplink has no spare camera port at four cameras. A small unmanaged switch supplies no camera VLAN management, so isolate it using a suitable upstream interface or choose a managed device when required.

At 64 cameras, a separate second main-stream session for each camera adds 260.096 Mbps average. At the example peak it raises total planned traffic to approximately 994.24 Mbps including the allowance. That is too close to a single nominal gigabit uplink for a reliable design. Distribute recording locally, share sessions where compatible or size the core and host interfaces for the resulting traffic. At 128 cameras the single-main example alone reaches 1,018.24 Mbps with its peak allowance. Camera count never establishes uplink sufficiency.

A core with four gigabit access ports can receive the four access links, but its recorder-facing link must carry the required aggregate. Extra SFP ports on the access switches do not create a faster core uplink. Link aggregation also does not automatically accelerate one flow.

## Indian supplier observations and wiring allowance

| Item and source | Observed INR | Availability and accounting |
| --- | ---: | --- |
| [D-Link NCB-C6UGRYR-305, LT Online](https://ltonlinestore.in/dlink-305mtr-cat-6-lan-cable-gray) | 13,350 per 305 m box | Page states GST included and permits adding to cart. Confirm stock and destination shipping |
| [Same cable, Snapdealcctv](https://snapdealcctv.com/product/d-link-cat6-utp-pure-copper-305mtrs-cable/) | 8,550 per 305 m box | Page states all taxes included. Stock not established. Description mixes UTP with foil wording, so obtain the exact manufacturer specification |
| [TL-SG1005P, IPVoice Lucknow](https://ipvoicetechnologies.in/buy-tp-link-tl-sg1005p-gigabit-poe-switch/) | 2,899 | Page shows 48 in stock. GST treatment not clear in the retrieved text |
| [TL-SG1005P, Moglix](https://www.moglix.com/tp-link-5-ports-gigabit-desktop-switch-with-4-ports-poe-tl-sg1005p/mp/msnnkqgyx1wv9x) | 2,949 including GST | Available on request and 56 W description, requiring revision verification |
| [TL-SG1218MPE, IPVoice Lucknow](https://ipvoicetechnologies.in/tp-link-tl-sg1218mpe-poe-switch/) | 15,999 | Shows in stock. GST treatment needs a written quotation |
| [TL-SG1218MPE, Computerspace](https://computerspace.in/products/tp-link-poe-switch-tl-sg1218mpe-16-port-giga-easy-smart-w-2ge-250w) | 14,489 including taxes | Product page says sold out, while collection search text said in stock. Treat as an unavailable price reference |

For a deliberately transparent new-cable allowance, assume 25 m routed length per camera plus 15% for termination and service loops. Buy whole 305 m reels. Pooling unused reels across installations can reduce allocated cost.

| Cameras | Planned cable m | Whole reels | Cable allowance using 8,550–13,350 INR per reel | Example PoE-switch listing subtotal | Cable plus switches, before unresolved switch GST and all excluded items |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 115 | 1 | 8,550–13,350 | 2,899 | 11,449–16,249 |
| 16 | 460 | 2 | 17,100–26,700 | 15,999 | 33,099–42,699 |
| 64 | 1,840 | 7 | 59,850–93,450 | 63,996 | 123,846–157,446 |

These material examples cover cable and PoE switches only. Lower prices may be available from other suppliers. They exclude cameras, core switch, optics/fiber, recorder, disks, compute, UPS, cabinet, patch cords, connectors, patch panels, conduit, surge devices, installation and travel. Outdoor-rated cable or shielded systems can cost differently. The cheaper cable endpoint has unverified stock. Obtain a Varanasi supplier bill of materials with landed GST-inclusive totals and inspect a sample reel before ordering the site quantity. Reusing verified existing cable can remove a large portion of this expense.

## Backup power, outdoor routing and heat

Back up the PoE switches, recorder and disks, analytics host, and router/ONT if remote access is needed during an outage. Powering only the recorder leaves cameras offline. Select UPS output in both W and VA and consult the exact manufacturer's runtime curve at the measured load. Battery age and temperature affect runtime. Schneider recommends output watt capacity 20–25% above load. [Schneider UPS sizing guidance](https://www.se.com/us/en/work/support/product-support/ups-buying-guide-for-selecting-a-battery-backup-system/)

An illustrative four-camera load might total 90 W at the wall after switch losses, recording, analytics and networking. Thirty minutes uses 45 Wh delivered to the equipment. With an assumed 80% conversion efficiency, 56.25 Wh is needed before battery reserve and ageing. This calculation cannot select a UPS battery or predict runtime. Repeat at actual night-time load and check the product curve and an outage test.

For external cameras, choose cable jackets, junction boxes, glands and equipment temperature ratings for the route and exposure. Follow the camera and surge-device manufacturers' installation requirements. Axis recommends a continuous shielded path and suitable grounding for its protected installations, with surge protection near equipment and the building entry as appropriate. Have the installer verify the complete grounding and bonding design. A UPS does not by itself protect every external data-cable path. [Axis power-surges guidance](https://whitepapers.axis.com/en-us/power-surges)

In Varanasi, survey rooftop cabinet heat, rainwater paths, dust, access for maintenance and night-time IR power before finalising equipment. Record the hottest observed cabinet and drive temperatures. A fanless product label does not establish safe operation in a closed hot cabinet.

## Reuse of coax and legacy recorders

First test whether the existing DVR/XVR exposes useful per-channel RTSP main and substreams over its LAN interface. If supported, the analytics host can consume those streams while existing coax recording continues. Check the exact channel resolutions and frame rates the recorder exports. This support varies by model and firmware.

If migration requires an encoder, match its analog standard to the cameras. A generic composite-video encoder does not establish compatibility with HD-TVI, AHD or HDCVI. Ethernet-over-coax adapters are another option for compatible IP-camera migrations, with their own distance and power tables. Axis documents both encoder and Ethernet-over-coax approaches. Price the adapters and added failure points against new cable. [Axis legacy video migration whitepaper](https://whitepapers.axis.com/en-us/video-encoders)

## Installer acceptance evidence

1. Retain a port map with camera ID, cable route, measured length, switch port, PoE allocation, IP address, stream codec and camera/recorder firmware. Keep credentials in the installation secret store.
2. Test cable wiremap, actual negotiated link speed, resistance balance where supported and sustained error counters. Save certification reports and the part numbers on the invoice.
3. Enable all IR lights and accessories together. Confirm no PoE overload, camera restart or voltage-related disconnect, including a simultaneous restart after power return.
4. Replay a busy day/night scene while recording every main stream, running analytics, opening the expected live grid and exporting footage. Measure payload peaks and packet/decoder failures on each uplink. Preserve a main-stream clip and verify source identity, duration, frame rate and timestamps.
5. Agree event-quality criteria before tuning substreams, FPS, masks or models. Use labelled examples of the actual problem and report missed events and nuisance alerts separately. A lower CPU reading cannot establish equal detection quality.
6. Exercise loss and return of internet, a camera, an access switch and mains power. Confirm recording and event recovery, timestamps and the promised UPS runtime. Save any missing-footage intervals and explain them in handover.

The final site quote should include wiring route metres, connector and enclosure counts, PoE peak allocations, switch revisions, expected simultaneous sessions, uplink loads, backup runtime and measured acceptance results alongside recorder and storage capacity.
