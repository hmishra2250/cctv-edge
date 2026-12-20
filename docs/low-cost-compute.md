# Low-cost compute for an Indian CCTV installation

Research snapshot on 20 December 2026. Prices below are observed retail offers, with variant and tax uncertainty stated. They establish procurement candidates. No Raspberry Pi, N100, N150 or refurbished desktop in this comparison has been benchmarked with this repository's full stack. The measured host remains Ubunex, an i7-14700HX laptop. Camera count alone cannot determine capacity.

The cheapest starting point is to reuse an adequate recorder, cameras, disks and vendor viewing app. Add an analytics computer when its alerts, search or integration justify the extra cost. Record the required capabilities before buying a computer. An existing recorder's motion or person detection can satisfy some installations without Frigate. Vendor notifications and app behaviour need an on-site acceptance test.

## Purchase evidence

| Exact offer | Observed INR | What the offer establishes | Unresolved issue before a customer quote |
| --- | ---: | --- | --- |
| Refurbished Dell OptiPlex 7040, i5-6500T, 8GB/256GB | 17,500 | Earlier same-day [verified variant snapshot](india-prices.md) includes GST and advertises one-year warranty | Current page was unavailable to this research fetch. Revalidate offer, adapter, serial and warranty. Sixth-generation graphics need their own codec and OpenVINO validation. |
| [PC ADDA Lenovo M720q, i5-8500T, 8GB/256GB](https://pcadda.com/products/lenovo-thinkcentre-m720q-tiny-refurbished-mini-pc) | 21,900 | Direct page's selected configuration, in stock, original adapter, advertised one-year hardware warranty and free India delivery | Search index showed 23,900 for the same configuration. Use a dated dealer quote. GST inclusion is unresolved. Base i3-8100T offer starts at 20,900. |
| [SkullSaints Carbon N100, 8GB DDR5/256GB NVMe](https://www.electroniksindia.com/products/carbon-by-skullsaints-mini-pc-12th-gen-intel-n100-dual-lan-triple-display-4k-hdmi-dp-type-c-ddr5-support-dual-band-wifi-bluetooth-4-2-m-2-nvme-2-5-sata-support-usb-3-2) | 34,999 | Embedded variant data lists this assembled configuration as available, advertised one-year warranty | GST and delivered total need confirmation. The advertised 21,999 price buys a barebone with no RAM or storage. Title says dual 2.5Gbps, specifications say Gigabit. Check actual NICs. |
| [SmartDesk Lite N150](https://www.smartdeskpc.com/products/smartdesk-lite-n150-mini-pc/2748213000000267936) | 18,880–34,880 before GST | Configurable range, GST explicitly adds 18%, advertised one-year warranty | Many variants render as out of stock. No exact assembled variant/price was resolved. This is a quote lead, excluded from cost totals. Retailer claims 32GB support while Intel lists 16GB for N150. |
| [Robu Pi 5 board, 4GB / 8GB](https://robu.in/product-category/raspberry-pi-5/) | 13,459 / 20,049 | Listed board prices, search product cards specify GST included | PSU, cooling, case, storage and accelerator are extra. Dynamic category page gave no dependable per-variant stock confirmation. Recheck exact product and checkout. |

No coupon, unverified marketplace bargain or USD-to-INR conversion is included. Disk and recorder offers are documented separately in [India prices](india-prices.md).

## What each platform can support

| Candidate | Practical pilot role | Codec and inference evidence | Main cost or operational constraint |
| --- | --- | --- | --- |
| Existing NVR alone | Continuous recording, vendor playback and supported native alerts | Exact recorder's channel, incoming bandwidth, AI channel and playback limits apply separately | Existing working hardware has zero incremental purchase cost. Custom CCTV Edge features require a separate integration path. |
| Existing NVR plus used Intel mini PC | Custom alerts and web UI while recorder keeps the archive | Frigate documents OpenVINO on sixth-generation Intel and newer. Its decode table specifies VAAPI for generations 6–7 and VAAPI or QSV for generations 8–12 | Inspect used fan, SSD health, adapter, BIOS recovery and warranty. Validate the shipped container against the exact GPU. |
| Existing NVR plus N100/N150 | Compact new Linux analytics appliance | Intel lists N150 Quick Sync, four cores and 24 GPU execution units. Frigate's external table reports N150 YOLOv9-t 320 at about 16ms. That is model inference under its test conditions | Full application, decode, simultaneous motion, browser viewing and summer temperatures still need a sustained device test. Frigate warns against Beelink EQ14. |
| Pi 5, initially without accelerator | Small gateway, recording/restream prototype or a limited analytics experiment | Official specification lists HEVC decode. Pi 5 has no hardware H.264 encoder. Encoding is possible in software | Complete appliance price and end-to-end camera load must be measured. Accelerators add model conversion, PCIe/driver and procurement work. |
| Larger used SFF desktop | Sites needing internal 3.5-inch recording disks and expansion | Verify actual CPU, iGPU and compatible driver in the supplied unit | More space, cooling and wall power. Obtain a complete delivered quote with drive bays, caddies and power cables. |

Evidence for Intel capability comes from [Intel N150 specifications](https://www.intel.com/content/www/us/en/products/sku/241636/intel-processor-n150-6m-cache-up-to-3-60-ghz/specifications.html), [Frigate OpenVINO guidance](https://docs.frigate.video/configuration/object_detectors/#openvino-detector), [Frigate decode presets](https://docs.frigate.video/configuration/hardware_acceleration_video/) and [Frigate's hardware guide](https://docs.frigate.video/frigate/hardware/). These are current moving documentation. Test compatibility with the project's pinned Frigate 0.17.2 image. Frigate explicitly warns that configured hardware decode failures do not automatically fall back to CPU.

### Correcting the older Pi assumption

[Raspberry Pi's encoding whitepaper](https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-010033-WP-1-H.264%20encoding%20performance%20on%20Raspberry%20Pi%205_series%20computers.pdf) reports 1080p30 software H.264 encoding with as little as 60% of one CPU core in its low-latency mode. That mode uses the ultrafast preset with several compression tools disabled. High-quality mode uses about 100–150% of a core. The tests isolate encoding from camera capture and processing. This corrects the older blanket statement in [hardware.md](hardware.md) that Pi encoding is enough for approximately one stream. It cannot establish concurrent decode, detection and browser capacity. This PDF was retrieved directly and its text inspected after the web reader failed.

The [official Pi 5 specification](https://www.raspberrypi.com/products/raspberry-pi-5/) confirms HEVC decode, two USB 3 ports, Gigabit Ethernet and a PCIe 2.0 x1 interface requiring an adapter. Use a complete accessory budget. A compatible camera H.264 substream copied to a browser can avoid a server video encode, where the transport and client accept it. HEVC archive storage and browser video may therefore use different streams.

## Storage attachment changes the appliance price

[Lenovo's M720 Tiny specification](https://psref.lenovo.com/Product/ThinkCentre_M720_Tiny?ViewSpec=true) documents one 2.5-inch drive plus one M.2 SSD and no RAID. A 3.5-inch surveillance drive cannot be fitted to that bay. Confirm the actual refurbished unit includes its SATA cable and caddy. Listed tested capacities are historical vendor configurations rather than a general physical capacity limit.

For an existing NVR installation, retain its archive and use a deliberately sized PC clip/metadata volume. If a new central recording disk is required, quote a compatible recorder bay, SFF chassis, powered USB enclosure or NAS separately. A powered enclosure needs an appropriate PSU and cooling. Check USB disconnect recovery, sustained writes and shared UPS coverage. A second continuous recording copy consumes another storage and write budget. An archive disk inside the NVR does not automatically become Frigate storage.

## Power and ongoing cost

Intel's N150 **6W processor base power** specifies the processor. It does not establish wall power for the mini PC, disks or PoE cameras. The PSU watt rating is its capacity. A quote should use the observed whole-system meter reading during representative recording, motion, app viewing and disk activity.

For an explicitly illustrative tariff of **₹8/kWh**, annual energy cost is `average wall W × 8.76 × 8`. This tariff is an assumption for comparison, without claims about a specific Varanasi connection.

| Assumed average whole-appliance power | Annual energy | Illustrative annual cost |
| ---: | ---: | ---: |
| 8W | 70.08kWh | ₹560.64 |
| 15W | 131.4kWh | ₹1,051.20 |
| 25W | 219kWh | ₹1,752 |
| 40W | 350.4kWh | ₹2,803.20 |

A hypothetical 10W saving is ₹700.80/year at that tariff, or ₹2,102.40 over three years before discounting. It does not justify any arbitrary purchase premium. Separately budget site support visits, replacement fans/disks, connectivity, battery replacement and spares. Hardware purchase cost, required storage and technician time can dominate a low-power CPU saving.

## Selling a defensible low-cost configuration

Offer recorder reuse first, then a measured analytics upgrade. Start a new-device comparison with a complete used eighth-generation Intel mini PC and a complete N100/N150, using identical inputs. The older sixth-generation offer remains a lower-price candidate requiring its own compatibility test. Pi remains a viable experiment when existing hardware or its physical interface makes it economical. None of the listed offers proves a cheapest complete system for every site.

Specify guaranteed functions and measured load for each quote. Include actual main/substream bitrates, retention, simultaneous motion, preview clients and full-grid use. Packet-copy the main archive stream when possible. Detect on a suitably detailed substream and measure whether small/distant people remain recognisable. Restrict expensive enrichments to events. For 1–128+ cameras, partition only after measuring each proposed node's sustained capacity and failure behaviour. No fixed 8/16/32-camera rating is established by the current laptop tests.

Before pricing delivery, resolve exact variant/serial, taxes, freight, licensed OS requirements, working Linux device access, supplied accessories, disk bays, PoE budget, UPS, warranty response and the cost of a spare. Test startup, loss/recovery of camera power and network, recording continuity and playback during motion. The current [one-core synthetic Frigate result](streams.md#one-core-retest) is a useful optimization signal. It remains separate from the service guarantee on a cheaper appliance.
