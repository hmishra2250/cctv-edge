# Indian CCTV configurations and Varanasi evidence

Research checked on 2026-12-20. This is a public-source evidence register, not a sales census. Manufacturer catalogs establish advertised capacity; retail listings establish offers; procurement documents establish requested configurations; deployment reports establish reported installations. None supplies representative Varanasi sales volumes or market shares.

The evidence supports keeping installed camera count separate from recorder channel capacity. Indian offers include partially populated recorders and non-power-of-two camera bundles. A 15-camera installation can use a 16-channel NVR; it should not be costed or benchmarked as 16 continuously active streams. A channel label also does not establish simultaneous decoding, analytics throughput, PoE port count, disk capacity, or retention.

## Recorder capacity evidence

| Input/channel configuration | Source and concrete example | Evidence boundary |
| --- | --- | --- |
| One camera without an NVR | [TP-Link India Tapo C200 V1](https://www.tp-link.com/in/home-networking/cloud-camera/tapo-c200/v1/) offers camera-local microSD recording up to 128 GB. | Product availability, not evidence of a one-channel NVR. Later hardware versions have different limits. |
| 4 / 8 / 16 / 32 / 64 / 128-channel NVR | [CP PLUS India NVR catalog](https://web.cpplusworld.com/products/nvr) lists these six categories. Examples include CP-UNR-4K2041-V4, CP-UNR-4K2081-V4, CP-UNR-4K4162-V4, CP-UNR-4K4322-V4, CP-UNR-4K5644-FI and CP-UNR-4K5128R8-EI. | Manufacturer catalog evidence. It does not establish local stock, certification of every variant, or which capacities sell most. |
| 10-channel NVR | Consistent CT-NVR-CH310 is described as supporting 10-channel 4K camera access in its [surveillance catalog](https://consistent.in/wp-content/uploads/2025/10/SURVIELLANCE-AND-NETWORKING-A4-SIZE-CATALOGUE-1.pdf). It is also listed on the [manufacturer's store](https://shop.consistent.in/collections/dvr). | Stronger than a reseller-only nonstandard-channel claim. Verify model revision and actual camera compatibility before quoting. |
| 36-channel NVR product label | Consistent's [2026 catalog](https://consistent.in/wp-content/uploads/2026/04/CATALOGUE-NEW-2026.pdf), indexed at PDF page 58, shows 36CH, 16CH and 10CH models. An older catalog names CT-NVR-CH536 but describes “36ch 4k output.” | Catalog category evidence with ambiguous wording. Do not infer that 36 simultaneous 4K decodes or analytics streams are supported; obtain its full input/bandwidth specification. |
| 24 analogue inputs, hybrid capacity up to 40 IP inputs | [Hikvision DS-7324/7332HQHI-K4 datasheet](https://www.hikvision.com/content/dam/hikvision/products/S000000001/S000000132/S000000133/S000000134/OFR000180/M000005749/Data_Sheet/UD11849B_Datasheet-of-DS-7324_7332HQHI-K4_V4.2.0_20180919.pdf) documents 24 and 32 analogue input models and IP maxima of 40 and 48 respectively. | Historical 2018 global manufacturer document, not current Indian stock or proof of simultaneous analogue-plus-maximum-IP operation. This is DVR/hybrid evidence, not a 24-channel pure NVR recommendation. |
| 8 / 16 analogue inputs with non-power-of-two IP modes | [Hikvision iDS-7200HQHI-K2/S datasheet](https://www.hikvision.com/content/dam/hikvision/uk/products/dvr/acusense/Datasheet-of-iDS-7200HQHI-K2_S_V4.26.130_20210517.pdf) describes maxima of 10/12 and 18/24 IP inputs depending on model and enhanced-IP mode. | Global historical documentation. Mode switching and the full model footnotes matter; these are not interchangeable with a native 12/24-channel NVR. |
| Up to 256 channels per recorder | [Dahua India network-recorder catalog](https://www.dahuatech.com/in/products/network-products/network-recorders) describes 256CH/unit in a 4U chassis and lists 128-channel enterprise units. | Advertised enterprise class, not a practical target for an untested cheap mini PC or proof of Indian installation counts. |

Retrieval caveat: Consistent PDFs were visible in the search index but direct web-tool opens failed during this research. The manufacturer store independently corroborates the 10-channel product. The 36-channel evidence therefore needs a downloaded current datasheet before use in a customer bill of materials.

A useful counterexample is [Hikvision DS-7608NXI-I2/4S](https://assets.hikvision.com/prd/normal/all/doc/m000000608/DS-7608NXI-I2_4S_Datasheet_20260203.pdf). It accepts eight IP cameras while advertising twelve-channel 1080p decoding. A search hit containing “12-ch” is not evidence of twelve input channels. Display grids such as 1/4/9/16 and 12 MP sensor resolution are also different quantities.

## Indian retail offers

These observations demonstrate that configurations are offered for sale. They do not prove completed purchases, installed counts, or popularity. Review counts and retailer “bestseller” labels are not a representative sales dataset.

| Cameras installed in offered kit | Advertised recorder capacity | Example |
| --- | --- | --- |
| 2 | 4-channel DVR | Hikvision two-camera kit in [Moglix's CCTV kit category](https://www.moglix.com/security/cctv-cameras-and-accessories/cctv-combo-kits/116142505). |
| 3 | 4-channel DVR | CP PLUS three-camera kit in the same category. |
| 4 | 4-channel DVR, or 8-channel DVR | Hikvision four-camera and CP PLUS four-camera offers in that category. |
| 5 | 8-channel DVR | CP PLUS four-bullet plus one-dome offer in that category. |
| 6 | 8-channel DVR | CP PLUS six-camera kit in that category. |
| 8 | 8-channel DVR | CP PLUS four-dome plus four-bullet offer in that category. |
| 12 | 16-channel DVR | CP PLUS twelve-camera offer in that category. |
| 6 | 8-channel NVR | [BuyCCTVs CP PLUS six-camera IP offer](https://buycctvs.com/cctv-combo/?combo_brand=cpplus&combo_cameras=6&combo_channel=8&combo_system=ip). |
| 12 | 16-channel NVR | [BuyCCTVs ONEVU twelve-camera IP offer](https://buycctvs.com/cctv-combo/?combo_brand=onevu&combo_cameras=12&combo_system=ip). |
| 15 | 16-channel NVR | [BuyCCTVs ONEVU fifteen-camera IP offer](https://buycctvs.com/cctv-combo/?combo_brand=onevu&combo_cameras=15&combo_system=ip). |

Moglix provides a second retail source for non-power-of-two camera bundles, reducing reliance on a single configurable storefront. Most examples above are analogue DVR kits. They demonstrate the installed-base segment an integration product may encounter, rather than proving each DVR exposes every channel through a standards-compliant stream.

## Varanasi and nearby Uttar Pradesh

| Evidence | Concrete observation | What can be concluded |
| --- | --- | --- |
| Primary institutional procurement, bank tender indexed in 2025 | [Punjab & Sind Bank Varanasi zonal-office BOQ, PDF page 71](https://punjabandsind.bank.in/system/uploads/tender/7911_2025070511461390889.pdf) specifies 12 dome plus 3 bullet IP cameras, one 16-channel recorder, and two 4 TB HDDs. | A specific 15-camera requested configuration with spare recorder capacity. The migrated bank-domain PDF was downloaded and page 71 text verified. This is a requested configuration, not a signed award or completed-installation claim. |
| Primary university governance record, 2022 | [BHU governing-body minutes dated 20 July 2022, agenda 10](https://bhu.ac.in/Images/files/GB%20Minutes%20%2820_07_2022%29.pdf) records a BECIL proposal for 300 additional cameras at 57 campus locations and resolves that the proposal be reviewed. | Institutional demand planning, explicitly not approval, expenditure, or proof of installation. |
| NIUA deployment case study | [NIUA ICCC surveillance case study, Varanasi section](https://iccc.niua.org/iccc/sector/use-case/8d8e353b98d5191d5ceea1aa3eb05d43) reports 425 surveillance cameras at major junctions. | Reported city deployment, not per-shop configuration or current total. Search-index text was available; direct retrieval failed. |
| Government compendium | [NITI for States AI use-case compendium, Varanasi section](https://www.nitiforstates.gov.in/public-assets/Best_Practices/Compendiums/Artificial%20Intelligence%20use%20case%20compendium.pdf) reports 525 cameras across 83 junctions, including 100 PTZ, and mentions 70 additional cameras. | Downloaded PDF page 69 verifies this text, but it repeats the Visakhapatnam deployment paragraph on PDF page 66 verbatim. This is a source-quality warning; do not use 525 as a reliable independent Varanasi total or add these figures together. |
| Dated secondary deployment report, 2022 | [ETGovernment, 28 April 2022](https://government.economictimes.indiatimes.com/news/governance/advanced-surveillance-varanasi-smart-city-operationalizes-face-recognition-system-for-stricter-policing/91139078) reports 2,183 cameras at 720 locations under the city surveillance project. | City infrastructure scale, not proof of residential penetration or a particular NVR fleet. |
| Dated secondary integration report, 2023 | [Times of India, 26 August 2023](https://timesofindia.indiatimes.com/city/varanasi/over-400-cctv-cameras-undergo-integration/articleshow/103078735.cms) reports integration of more than 400 privately installed cameras and names banks, schools, hospitals, petrol pumps, gyms and parking among participating settings. | Evidence of an existing mixed private-camera integration use case. It does not establish legal access to any customer's streams or their vendor/channel distribution. |
| Varanasi installer offer | [Music Media Communication's installation page](https://musicmediacommunication.com/cctv-installation-varanasi/) describes 2–4-camera home systems, HD/IP/Wi-Fi/4G/solar offerings, mobile viewing setup, and repair work. | Local seller positioning and service availability, not independently audited installation history. |
| Varanasi advertised price anchors | [Deepak G's Varanasi installer page](https://deepakg.in/cctv-installation-varanasi) advertises a single-camera setup from ₹3,500, four-camera HD systems at ₹8,000–₹16,000 and eight-camera installations at ₹18,000–₹35,000, subject to survey. | Seller-provided indicative prices observed at retrieval. They are not validated transaction prices, a local average, or directly comparable with AI appliances and ongoing support. |

A cautionary procurement example is the [mirrored Sujabad Domri 2026 RFP](https://www.tenderfiles.com//TenderDocuments/72026/22/c08dd7c2-6092-4a1e-b86c-d27c1afd9ed2?FileName=RFP_Item1_CCTV_Sujabad_Domri.pdf). Its summary says 30 camera points, while listed camera quantities are 22 plus 15, totaling 37. It also describes two 32-channel NVRs. Do not use its conflicting camera count to calibrate a quote without the original BOQ and any corrigenda.

## Implications for a configuration planner

Treat the following as research-derived requirements for evaluation, not measured demand rankings.

- Accept every positive integer camera count. Keep actual active streams, maximum recorder inputs, physical PoE ports, local display decoding, simultaneous playback, analytics channels, bandwidth and disk bays as separate fields.
- Exercise non-power-of-two examples such as 3, 5, 6, 7, 10, 12, 15 and 30 alongside 1, 2, 4, 8, 16, 32, 64 and 128. Include 24, 36, 48, 96, 129 and 256 as capacity/boundary scenarios. Some are engineering scenarios, not configurations observed in this local evidence set.
- Preserve separate analogue-DVR, IP-NVR, hybrid and standalone-camera paths. Inventory the exact model, firmware, enabled modes and accessible stream count before declaring compatibility.
- Allow spare capacity and multiple recorder groups. A customer may connect 15 cameras to a 16-channel recorder or combine several independent recorders; neither means every purchased channel is active.
- Base retention on measured bitrate, actual camera count and recording schedule. A bundle's disk size or vendor claim of backup days does not prove retention at another codec, frame rate or scene complexity.
- Separate a basic installed CCTV quote from the additional analytics device, installation, power backup, storage, networking, remote support and maintenance. Low advertised HD-kit prices make those additions material to a value proposition.

The missing evidence is a representative local transaction sample. To estimate what sells, collect anonymized dealer quotations or invoices with camera count, recorder model, type, disk capacity, installation labour, date and customer segment. Until then, describe 2/4/8/16 as convenient product tiers supported by public offers, not as established Varanasi market shares or the only configurations worth supporting.
