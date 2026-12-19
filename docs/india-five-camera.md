# Five-camera sourcing example for India

Retrieved 20 December 2026. This is a component pricing example for a site survey in Varanasi. No seller was contacted and no order was placed. Prices are retailer observations, with delivery, stock quantity and exact hardware revision still to confirm.

| Component | Quantity | Displayed unit price | Extended cost | Listing evidence |
| --- | ---: | ---: | ---: | --- |
| TP-Link VIGI C320I, 4 mm, UN region | 5 | ₹2,800 | ₹14,000 | [SS TechMart](https://www.sstechmart.in/p/tp-link-vigi-c320i-2mp-ip-waterproof-outdoor-bullet-network-camera) says in stock, GST included, bill and warranty. Hardware version and five-unit availability are unspecified. Shipping depends on postcode. |
| TP-Link TL-SF1009P, eight PoE ports | 1 | ₹2,450 | ₹2,450 | [LT Online Store](https://ltonlinestore.in/tplink-sf1009p-9-port-desktop-switch-with-8-port-poe) includes GST, lists three-year warranty and accepts cart quantities. Physical stock and revision are unverified. |
| D-Link NCB-C6UGRYR-100, 100 m roll | 1 | ₹4,350 | ₹4,350 | [LT Online Store](https://ltonlinestore.com/dlink-100mtr-cat-6-utp-cable-grey) body price includes GST and offers add-to-cart. The page title retains ₹3,950, so use the body price and reconfirm checkout. |
| **Camera, switch and cable subtotal** | | | **₹20,800** | Excludes recorder, disk, analysis computer and installation. |

The cable allowance assumes five measured routes of at most 15 m each, plus 25 m combined slack and termination allowance. Actual routing determines the roll count. Exclusions include patch leads, RJ45 terminations, junction boxes, conduit, surge protection, earthing, UPS, rack, drilling, labour, transport and service margin. This subtotal cannot be advertised as an installed system price.

## Site hardware budget

Combine this basket with the [recorder, disk and optional computer](india-prices.md) only where needed.

| Installation | Component arithmetic | INR |
| --- | --- | ---: |
| Add five new cameras where the existing NVR and disk have capacity | Cameras + switch + cable | ₹20,800 |
| New recorder with minimal storage | ₹20,800 + CP-UNR-108F1 ₹5,829 + WD23PURZ 2 TB ₹11,999 | ₹38,628 |
| New recorder with more storage | ₹20,800 + CP-UNR-108F1 ₹5,829 + WD44PURZ 4 TB ₹17,490 | ₹44,119 |
| Add a used Dell to the 2 TB installation | ₹38,628 + ₹17,500 | ₹56,128 |
| Add a used Dell to the 4 TB installation | ₹44,119 + ₹17,500 | ₹61,619 |

If the cameras, network and recorder are already installed, the incremental example is just ₹17,500 for the computer. Verify its decoder, detector, heat and [measured throughput](frigate-pilot-acceptance.md) on all five streams before promising coverage. The computer is optional for the recorder's own continuous recording. None of these totals include installation, maintenance or margin.

## Compatibility and power evidence

The [official C320I V1.20 4 mm specifications](https://www.tp-link.com/in/business-networking/vigi-network-camera/vigi-c320i/v1.20%20%284mm%20lens%29/) specify 1920×1080, H.264/H.265 main and secondary streams, RTSP, ONVIF profiles S/T and IEEE 802.3af/at class 0 PoE with a 5.5 W maximum. Five matching V1.20 cameras therefore total 27.5 W at the endpoints. Cable losses and the rest of the system add power. The retail listing does not establish that revision, so this calculation applies conditionally to V1.20.

The [official TL-SF1009P specifications](https://www.tp-link.com/in/business-networking/soho-switch-poe/tl-sf1009p/) provide eight PoE ports, one additional network port, 100 Mbps links and a 65 W total PoE budget. This supplies enough nominal budget for the conditional 27.5 W camera total. Confirm simultaneous startup with all infrared lamps active. The manufacturer gives a 0–40°C operating range and cuts lower-priority port power on overload. Place it where the surveyed enclosure temperature stays within specification. The optional extended-distance mode reduces port speed to 10 Mbps. Standard mode suits the assumed short routes.

An eight-port [TL-SG1008P](https://www.tp-link.com/in/business-networking/unmanaged-switch/tl-sg1008p/) has only four PoE ports. Five powered cameras require a switch with enough powered ports or another power source.

The [D-Link India cable datasheet](https://its.dlink.co.in/assets/patt_1539066905.pdf) specifies solid bare copper and an FR-PVC sheath. It contains a gauge inconsistency, with 24 AWG in construction and 23 AWG in the ordering description. Confirm the actual reel marking. Outdoor UV and water exposure suitability is unestablished by that sheet. Exposed routes require a suitable cable or protected route specified after survey.

## Example traffic and storage calculation

Five main streams at a configured 2 Mbps total 10 Mbps. If each secondary stream is separately configured to 256 kbps, camera output totals approximately 11.28 Mbps before audio and protocol overhead. Direct secondary-stream analysis and main-stream recording are possible within the documented stream formats. Cross-brand recorder authentication, playback, events and stream concurrency still need a physical interoperability test.

For continuous main-stream recording, five × 2 Mbps × 86,400 seconds ÷ 8 equals 108 GB per day in decimal units. Fourteen days requires 1.512 TB of video, or 1.89 TB nominal disk space with a 20% free-space allowance. Audio, container overhead, filesystem use and bitrate variation increase this estimate. A 2 TB disk leaves just 88 GB of additional writes before crossing the 20% reserve. An average above 2.1164 Mbps per feed exhausts that room. For uncertain bitrates or future cameras, provision 4 TB. Measured retention should determine the final disk choice. A 2 Mbps setting does not establish acceptable identification detail or low-light quality.

## Hardware revision and sales status

The [manufacturer November 2026 end-of-sale list, page 97](https://static.tp-link.com/upload/manual/2026/202611/20261119/EOS%20List_Business-V8.pdf#page=97) lists C320I 4 mm UN V1.0 and IN V1.80 with a 20 March 2025 end-of-sale date. That evidence applies to those exact revisions. It does not establish V1.20 sales status or a firmware-support deadline. Obtain the box-label revision and current regional firmware/warranty information before turning this example into a quote.

Online prices provide a reference for supplier negotiation. They do not establish Varanasi distributor inventory, common local installation sizes, installation labour or a citywide market price. An on-site survey and an itemised local supplier quote remain unmeasured parts of the commercial pilot.
