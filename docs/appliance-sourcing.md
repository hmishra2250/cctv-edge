# Integrated appliance sourcing for India

Checked on 20 December 2026. This is a concrete procurement and qualification recommendation for a product sold with CCTV Edge. Prices come from Indian sellers and their exact variant data. None of these physical mini PCs has been tested by this project. Measured Ubunex performance establishes test methods and cannot certify their camera capacity.

## Choose the initial platform

Qualify a **new Intel N150 mini PC with 16 GB RAM, 512 GB SSD, Intel integrated graphics and Ethernet** as the standard analytics appliance. Use the CPU for motion, event rules and the application, Intel video hardware for decoding, and compare OpenVINO GPU against OpenVINO CPU for the detector. This gives two inference paths using the purchased hardware. Start with one detector process and retain the recorder's original archive. Add a separate accelerator only when it meets a measured capacity or power requirement at lower complete cost.

The procurement reference is the **Skullsaints Ash N150 16 GB / 512 GB**, listed at **₹38,999** and available in the seller's variant endpoint at retrieval. This is a qualification target, awaiting Linux, fan behaviour, SSD endurance and sustained camera tests. Its exact RAM repairability is unresolved because the page uses both LPDDR5 and DDR5 descriptions. Require the supplier to identify the actual board and replaceable parts. [Seller product](https://www.electroniksindia.com/products/ash-by-skullsaints-mini-pc-intel-twin-lake-n150-16gb-lpddr5-triple-display-support-m-2-nvme-wifi-5-bluetooth-5-2)

Offer a **refurbished Lenovo M720q i5-8500T 8 GB / 256 GB at ₹21,900** as a lower-cost qualification target, with a **16 GB / 512 GB version at ₹29,900** where metadata, clip volume or additional services need it. The seller advertises the original adapter, one-year hardware warranty and free India delivery. GST treatment needs confirmation. [Exact configurable listing](https://pcadda.com/products/lenovo-thinkcentre-m720q-tiny-refurbished-mini-pc)

The M720q has serviceable SO-DIMM memory and SSDs. Its CPU generation introduces a lifecycle concern for a newly sold multi-year appliance. Intel lists the i5-8500T's end of servicing updates as 30 June 2025. This does not mean Linux ceases to work. It makes the refurbishment discount, expected service life and firmware plan explicit purchasing factors. [Intel processor specification](https://www.intel.com/content/www/us/en/products/sku/129941/intel-core-i58500t-processor-9m-cache-up-to-3-50-ghz/specifications.html), [Lenovo platform specification](https://psref.lenovo.com/Product/ThinkCentre_M720_Tiny?tab=spec)

## Exact purchase comparison

The endpoints append `.js` to the linked product URL. Returned prices use paise. Variant availability is a snapshot, with no delivery commitment to a Varanasi postcode. No coupon or currency conversion is included.

| Complete computer or module | Observed price | Availability and qualification issue |
| --- | ---: | --- |
| M720q i5-8500T, 8 GB / 256 GB | ₹21,900 | Available. Lowest fully specified option here. CPU, UHD 630 and adapter included. |
| M720q i5-8500T, 16 GB / 512 GB | ₹29,900 | Available. Specify both RAM modules, SSD health and warranty. |
| M720q i3-8100T, 16 GB / 512 GB | ₹26,900 | Available. Less CPU headroom. No pipeline result for this configuration. |
| [Ash N150, 16 GB / 512 GB](https://www.electroniksindia.com/products/ash-by-skullsaints-mini-pc-intel-twin-lake-n150-16gb-lpddr5-triple-display-support-m-2-nvme-wifi-5-bluetooth-5-2) | ₹38,999 | Available. One-year warranty advertised. GST inclusion and delivered price unresolved. |
| [Shadow N100, 16 GB / 512 GB](https://www.electroniksindia.com/products/shadow-by-skullsaints-mini-pc-12th-gen-intel-n100-4k-hdmi-dual-display-dual-band-wifi-bluetooth-4-2-micro-sd-card-support-large-cooling-fan) | ₹32,999 | Unavailable in exact variant data. The ₹18,999 offer has no RAM or storage. |
| [Carbon N100, 16 GB / 512 GB](https://www.electroniksindia.com/products/carbon-by-skullsaints-mini-pc-12th-gen-intel-n100-dual-lan-triple-display-4k-hdmi-dp-type-c-ddr5-support-dual-band-wifi-bluetooth-4-2-m-2-nvme-2-5-sata-support-usb-3-2) | ₹49,999 | Available. The ₹21,999 headline is barebone. Cost exceeds the assembled Ash in this snapshot. |
| [Pi 5 AI HAT+ 13 TOPS, Hailo-8L](https://robu.in/product/raspberry-pi-ai-hat-13-tops/) | ₹7,749 including GST | Out of stock. Accessory for Pi 5. Whole host still required. |
| [Same HAT at CrazyPi](https://www.crazypi.com/raspberry-pi-ai-hat-plus-13-tops-hailo-8-india) | ₹7,290 | Listed in stock. GST and delivered total unresolved. |
| [Coral USB Accelerator](https://compoindia.com/product/g950-01456-01-coral-usb-accelerator/) | ₹11,500 before GST, ₹13,570 with 18% | Seller lists stock. No video decoder. Requires a compiled Edge TPU model. |

Do not price a Hailo chip listing as a complete PCIe accelerator. For example, the inexpensive HNC1LBI11BH distributor offer is a component for board manufacturing, with its own integration requirements.

## A bill of materials that can become an installed product

| Item | Standard new unit | Budget refurbished unit |
| --- | ---: | ---: |
| Selected computer with RAM, SSD, chassis and adapter | ₹38,999 | ₹21,900 |
| [APC BX600C-IN 600 VA / 360 W UPS](https://www.moglix.com/apc-black-360w-ups-inverter-bx600c-in/mp/msn2qnskj52umj) | ₹4,299 including taxes | ₹4,299 including taxes |
| Computer plus UPS subtotal | **₹43,298** | **₹26,199** |
| Separate NPU | ₹0 initially | ₹0 initially |
| Recorder and surveillance disk | Retain existing or quote separately | Retain existing or quote separately |
| Camera switch, cameras, cable, mounting and labour | Site survey | Site survey |
| Delivery, GST adjustments, spares, support and margin | Dealer quote | Dealer quote |

The computer/UPS figures are partial materials totals. They exclude the recording system and all unresolved lines. This UPS listing has no automatic shutdown software. Its watt rating establishes output capacity, with runtime requiring an actual combined-load test. Protect the recorder, PoE switch and network as well as analytics. Do not promise a backup duration from VA alone. An existing adequate UPS removes this purchase line.

A Pi 5 Hailo design remains a cost challenger. The [Robu Pi 5 kit category](https://robu.in/product-category/raspberry-pi-kit/) lists a 4 GB starter kit at ₹17,939. Adding the ₹7,290 HAT yields ₹25,229 before UPS, further storage, confirmed HAT-compatible case/cooling and delivery/tax adjustments. Exact kit contents and stock need confirmation. This is not comparable to a 16 GB / 512 GB computer. The HAT occupies the Pi PCIe connection, so storage expansion needs its own layout. [Raspberry Pi AI accessory documentation](https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html)

## CPU, GPU and NPU processing choices

| Processing path | Practical qualification decision |
| --- | --- |
| CPU inference with Intel video decode | Baseline on the selected computer. Preserve CPU time for motion, database, application and exports. |
| OpenVINO Intel GPU inference with Intel video decode | Initial optimization target. Check contention, maximum simultaneous motion and memory bandwidth. Reuse the integrated accelerator already purchased. |
| Intel CPU plus Hailo-8/8L | Expansion candidate when a compatible compiled detector improves complete cost or capacity. Requires the correct PCIe/M.2 carrier, lanes, cooling, HEF and HailoRT. Pi HATs do not plug into an arbitrary PC. |
| Intel CPU plus Coral | Useful where an installed Coral or compatible legacy deployment already exists. Current Frigate guidance discourages buying Coral for a new installation. |
| Core Ultra with integrated NPU | Premium candidate for parallel detection and enrichment. Obtain a full computer quote and test the NPU firmware/container combination before treating TOPS as useful capacity. |

Frigate's current documentation supports OpenVINO CPU/GPU/NPU, Hailo-8/8L and Edge TPU paths. Hailo requires compiled HEF models. Intel NPU firmware must match the container driver's requirements. Its current recommendation assigns detection to a compatible NPU and enrichments to the GPU on Core Ultra. This project's Frigate 0.17.2 pin needs separate compatibility checks against these moving docs. [Detector documentation](https://docs.frigate.video/configuration/object_detectors/)

Intel video decoding is a distinct function from model inference. Frigate documents VAAPI for eighth-generation Intel and VAAPI or QSV for supported profiles. Verify H.264 and H.265 separately. Explicitly configured acceleration has no automatic CPU fallback. [Decoding documentation](https://docs.frigate.video/configuration/hardware_acceleration_video/)

Neither Coral nor a Hailo detector replaces decoding or CPU motion processing. Current Frigate guidance favours newer accelerator options over a newly purchased Coral. [Hardware guidance](https://docs.frigate.video/frigate/hardware/) Coral requires supported, quantized and compiled TensorFlow Lite operations, so an arbitrary ONNX detector cannot run unchanged. [Coral model requirements](https://coral.ai/docs/edgetpu/models-intro/)

## Heat, servicing and cost break-even

Intel lists N150 at four cores, 24 GPU execution units, 16 GB supported memory and 6 W processor base power. The computer's wall power includes memory, storage, conversion losses, cooling and peripherals. Measure watts during concurrent recording, detection and viewing. [Intel N150 specification](https://www.intel.com/content/www/us/en/products/sku/241636/intel-processor-n150-6m-cache-up-to-3-60-ghz/specifications.html)

At the illustrative ₹8/kWh tariff, saving 10 W continuously saves ₹700.80/year. The new Ash costs ₹17,099 above the 8 GB refurbished M720q, or ₹9,099 above its 16 GB version. Energy-only payback at a hypothetical 10 W difference is 24.4 or 13.0 years respectively. These are arithmetic examples, with no measured watt difference. Choose the new platform for a justified support and capability benefit. A separate ₹7,290 accelerator needs a measured capacity advantage or another quantified saving. Its TOPS rating cannot establish payback.

The M720q provides two memory slots, M.2 storage and a 2.5-inch bay. A 3.5-inch surveillance disk needs a different chassis or the retained recorder. Require a functioning fan, clean cooling path, adapter label, SSD wear report and power-recovery setting on the refurbished unit. Verify replacement fan and adapter supply for either platform. Mount with airflow away from the NVR exhaust and test at the installation's hottest enclosure temperature. Retail fanless or quiet-PC marketing is insufficient evidence for a Varanasi summer.

Record commissioning results for each physical configuration. Reuse [installation acceptance](acceptance.md), [hardware probing](hardware-probe.md), [recording comparison](verify-recording.md) and the labelled replay comparison before assigning its camera count. Sell a measured concurrent workload including stream profiles, motion, viewer count, recording and exports. For larger sites, repeat the qualified appliance by building or recorder, with separate recording and failure domains. No 8/16/32-camera rating follows from a laptop's inference benchmark.
