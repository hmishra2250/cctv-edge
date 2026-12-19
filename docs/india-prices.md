# India retail price evidence for CCTV Edge

Research type: current retail evidence. Retrieved **20 December 2026, IST**. These are specific listings, not market averages, wholesale quotations or guaranteed Varanasi delivery prices. No purchase, reservation or vendor contact was made.

Use the figures as editable quotation inputs. Recheck the selected variant, GST invoice, adapter, stock, delivery postcode and warranty before committing a customer price. Retailer descriptions establish the offer; manufacturer specifications and site testing establish suitability. See [recorder constraints](recorder-options.md) and the [site sizing assumptions](varanasi.md).

## Compute: distinguish a complete configuration from a board or barebone

| Listed device and exact configuration | INR listing | Condition and availability observed | Tax, warranty and completeness caveats |
| --- | ---: | --- | --- |
| [Kedia refurbished Dell OptiPlex mini, i5-6500T, **8GB / 256GB SSD**][dell] | **₹17,500** | Refurbished, advertised Grade A; variant available, page reports 18 units | GST included; advertised 1-year warranty. Confirm supplied power adapter and exact chassis. The URL contains 16GB/512GB, but that is **not** the ₹17,500 variant. |
| [SkullSaints Carbon N100, **no RAM / no storage / no OS**][carbon] | **₹21,999** | New retail listing; variant available | Barebone. GST invoice offered, but displayed-price GST inclusion was not explicit in retrieved text. Shipping calculated at checkout; 1-year warranty advertised. |
| [Same Carbon N100, **8GB DDR5 / 256GB NVMe / Windows 11 Pro**][carbon] | **₹34,999** | Variant available | RAM and SSD included in this variant; same unresolved GST and shipping treatment. This is the relevant assembled-system comparison. |
| [Same Carbon N100, **16GB DDR5 / 512GB NVMe / Windows 11 Pro**][carbon] | **₹49,999** | Variant available | Same tax/shipping caveats; no coupon assumed. |
| [Orange Pi Zero 3, H618, **4GB board**][orange] | **₹9,500** | **Backorder** | Board price, not a finished appliance. PSU, boot media, enclosure and cooling are unpriced. Visible page does not settle GST; its structured offer reports tax excluded. Obtain final tax treatment rather than assuming ₹9,500 delivered. |

The Dell and Carbon exact variant prices/availability were also checked against their retailers' public product JSON endpoints: [Dell variants][dell-json], [Carbon variants][carbon-json]. Those endpoints can change and do not reserve stock. None of these prices establishes measured wall power, Frigate camera capacity, detector throughput or reliability in Varanasi summer conditions.

A second [used Dell i5-6500T 8GB/256GB listing at Sushwa][sushwa] showed **₹18,880**, in stock, but its specification says six months' warranty while its FAQ says one month. GST inclusion was not explicit. It is a corroborating offer, excluded from the examples because its warranty terms conflict.

## Surveillance storage: available and unavailable offers are different inputs

| Exact drive, retailer | INR listing | Stock and condition evidence | GST / warranty caveats |
| --- | ---: | --- | --- |
| [WD Purple **2TB WD23PURZ**, MDComputers](https://mdcomputers.in/product/wd-purple-2tb-hard-drive-wd23purz) | **₹11,999** | In stock on 20 December 2026 | Inclusive of all taxes. Confirm delivery to the site and warranty. |
| [WD Purple **4TB WD44PURZ**, MDComputers][wd4] | **₹17,490** | In stock; retailer Q&A says it sells new items | Inclusive of all taxes; advertised 3-year warranty. Free delivery displayed, subject to postcode serviceability. |
| [Seagate SkyHawk **6TB ST6000VX009**, PrimeABGB][sky6] | **₹26,474** | Retail product offer; page says 3 left, add-to-cart enabled; not advertised as refurbished | GST inclusion was not established from product text; shipping extra if charged. Advertised 3-year warranty. |
| [Seagate SkyHawk **AI 8TB ST8000VE001**, PrimeABGB][sky8] | **₹40,052** | Retail product offer; page says 2 left, add-to-cart enabled; not advertised as refurbished | GST inclusion unresolved. Page conflicts: specification says 3 years, additional information says 5 years. Verify invoice/serial warranty. This is the **AI** model, not evidence for the cheapest standard 8TB drive. |

Do not use the much lower [MDComputers 6TB ₹12,699][unavailable6] or [8TB AI ₹19,200][unavailable8] figures as an immediately purchasable bill of materials: both pages explicitly reported **out of stock**. Their prices are useful only as dated unavailable-offer evidence. No assumed restock date or substitute price is used here.

A 3.5-inch surveillance disk is not a drop-in internal disk for these mini PCs or SBCs. The examples put it in a compatible recorder bay; no enclosure, USB adapter or NAS cost is silently included.

## Representative diskless IP recorders

These prices came from direct retrieval of the retailer's current product HTML, including visible price/stock and structured offer data. Search-index versions of the same pages returned older prices and shipping dates. The directly retrieved values below take precedence for this snapshot.

| FGTech offer | INR, including tax | Observed stock | Offer constraints |
| --- | ---: | --- | --- |
| [CP PLUS **CP-UNR-104F1**, 4 channels][nvr4] | **₹4,799** | 3 | Recorder only. Listing specifies one HDD bay, up to 8TB, and no built-in PoE. |
| [CP PLUS **CP-UNR-108F1**, 8 channels][nvr8] | **₹5,829** | 53 | Recorder only. Listing advertises 80Mbps and up to 8TB. Confirm exact supplied revision and bay count against its datasheet, rather than the site's generic SATA variant selector. |
| [CP PLUS **CP-UNR-4K4162**, 16 channels][nvr16] | **₹12,529** | 1 | URL retains `-v3`, while current title drops that suffix. Listing describes two 10TB bays and 160Mbps; verify supplied revision before relying on those limits. |

The retailer advertises free standard courier delivery, but postcode serviceability was not checked. Some displayed dispatch estimates were already in the past, so stock counts and delivery timing remain provisional. No ₹1 placeholder listing, bank-transfer discount, coupon, HDD, PoE switch or camera is included. These are IP NVR examples; an existing coaxial DVR installation requires its own recorder/camera compatibility assessment.

## Explicit incremental hardware examples

The following arithmetic uses the **GST-inclusive Dell, 4TB WD and FGTech** figures above. It avoids combining tax-ambiguous PrimeABGB/Carbon/Orange Pi amounts into an apparently tax-complete total. These examples price components; they do not certify a camera count for the PC's analytics.

| Example | New components purchased | Incremental INR |
| --- | --- | ---: |
| Reuse cameras, suitable NVR, sufficient disks, network and power | One Dell 8GB/256GB sidecar | **₹17,500** |
| Reuse suitable NVR; add/replace one recording disk | Dell ₹17,500 + one WD 4TB ₹17,490 | **₹34,990** |
| Replace recorder for up to 4 IP inputs; reuse cameras/network/power | 4-channel NVR ₹4,799 + one WD 4TB ₹17,490 | **₹22,289**; with Dell **₹39,789** |
| Replace recorder for up to 8 IP inputs; reuse cameras/network/power | 8-channel NVR ₹5,829 + one WD 4TB ₹17,490 | **₹23,319**; with Dell **₹40,819** |
| Replace recorder for up to 16 IP inputs; reuse cameras/network/power | 16-channel NVR ₹12,529 + two WD 4TB at ₹17,490 each | **₹47,509**; with Dell **₹65,009** |

The last example has **8TB aggregate nominal capacity across two disks**, conditional on recorder compatibility and its disk management. It assumes no RAID or redundancy. A smaller channel count does not force purchasing a new NVR: an adequate existing recorder has **₹0 recorder purchase cost**.

For comparison only, 2Mbps per camera continuously for 14 days, with 20% of nominal disk capacity left free, requires approximately **0.756 / 1.512 / 3.024 / 6.048TB** for **2 / 4 / 8 / 16** cameras. Formula: `cameras × Mbps × 0.0108 × days / 0.8`, in decimal TB. This excludes fixed filesystem/recorder overhead, audio, bitrate bursts, snapshots and a second copy of footage. Thus a 4TB offer can cover the 8-camera arithmetic example, while a 6TB disk misses the 16-camera example even before those additions. Actual retention must use measured bitrate and the site's recording policy.

Record the **disk delta** correctly: adding a 4TB disk to an approved empty bay adds 4TB nominal; replacing a 2TB disk with 4TB adds only 2TB nominal. In either case the purchase cost is the full **₹17,490**, before any separately documented resale credit. Capacity on an NVR does not automatically provide Frigate event-clip storage; avoid budgeting a second continuous recording copy unless the product needs it.

Every total excludes cameras, PoE switch/injectors, cabling and terminations, router/internet, UPS and battery, rack/enclosure, surge protection, display, extra adapters, labour/travel, installation, support reserve, backup, electricity, financing and margin. No estimated cost for those items has been invented. The included PC SSD is not a promised retention volume; OS, application and clip space need their own budget. Obtain a Varanasi dealer quote and postcode delivery confirmation before turning these dated retail examples into a customer offer.

[dell]: https://refurbishedpc.in/products/refurbished-dell-optiplex-7040-mini-pc-intel-core-i5-6th-gen-16-gb-ddr4-ram-512-gb-ssd-windows-11-wifi-ms-office-intel-hd-graphics-usb-ethernet-dp-black?variant=46208667877604
[dell-json]: https://refurbishedpc.in/products/refurbished-dell-optiplex-7040-mini-pc-intel-core-i5-6th-gen-16-gb-ddr4-ram-512-gb-ssd-windows-11-wifi-ms-office-intel-hd-graphics-usb-ethernet-dp-black.js
[carbon]: https://www.electroniksindia.com/products/carbon-by-skullsaints-mini-pc-12th-gen-intel-n100-dual-lan-triple-display-4k-hdmi-dp-type-c-ddr5-support-dual-band-wifi-bluetooth-4-2-m-2-nvme-2-5-sata-support-usb-3-2
[carbon-json]: https://www.electroniksindia.com/products/carbon-by-skullsaints-mini-pc-12th-gen-intel-n100-dual-lan-triple-display-4k-hdmi-dp-type-c-ddr5-support-dual-band-wifi-bluetooth-4-2-m-2-nvme-2-5-sata-support-usb-3-2.js
[orange]: https://hobbify.in/product/orange-pi-zero-3-4gb-ram-ddr4-allwinner-h618-wifi-bluetooth-mini-pc-orange-pi-zero3-development-board-sbc-single-board-computer-india/
[sushwa]: https://sushwa.com/product/Used-I5-6th-gen-Mini-PC?tag=Used+DDR4+RAM
[wd4]: https://mdcomputers.in/product/wd-purple-4tb-hard-drive-wd44purz
[sky6]: https://www.primeabgb.com/online-price-reviews-india/seagate-skyhawk-6tb-256mb-cache-surveillance-desktop-internal-hard-disk-drive-st6000vx009/
[sky8]: https://www.primeabgb.com/online-price-reviews-india/seagate-skyhawk-ai-8tb-3-5-inch-sata-6-gb-s-7200rpm-internal-hard-disk-drive-st8000ve001/
[unavailable6]: https://mdcomputers.in/product/seagate-skyhawk-surveillance-6tb-st4000vx0131
[unavailable8]: https://mdcomputers.in/product/seagate-skyhawk-ai-8tb-hard-drive-st8000ve001
[nvr4]: https://fgtechstore.com/product/cp-unr-104f1/
[nvr8]: https://fgtechstore.com/product/cp-unr-108f1/
[nvr16]: https://fgtechstore.com/product/cp-plus-cp-unr-4k4162-v3/

## Reproduce a comparison

The [four-row example](india-retail-sample.csv) uses the check-date retail inputs above. The manufacturer specifies 80 Mbps incoming and recording with one SATA bay for both [CP-UNR-104F1](https://cpplusworld.com/cp-unr-104f1) and [CP-UNR-108F1](https://cpplusworld.com/cp-unr-108f1). These are rated maxima. Adjust for reserves, confirm compatibility of the disk and confirm delivered price before use. The 16-channel listing's hardware revision is ambiguous, so it is excluded from automatic ranking.

Paste the CSV into the [local planner](site-quote.md) or run this example.

```sh
python3 scripts/compare_recorders.py docs/india-retail-sample.csv --cameras 5 --bitrate-mbps 2 --peak-mbps 4 --retention-days 14
```

Five inputs at those rates need 1.89 TB with 20% free space. The eight-channel option with a 2 TB disk costs ₹17,828, leaving only 5.8% above the requirement. At 2.12 Mbps average per feed the 2 TB drive no longer covers all five cameras. The same recorder with one 4 TB disk costs ₹23,319. Two four-channel recorders with a 2 TB disk each cost ₹33,596. With a 4 TB disk each they cost ₹44,578. These rows price new recording hardware only. Reuse a compatible recorder and disk if they meet the measured requirement.
