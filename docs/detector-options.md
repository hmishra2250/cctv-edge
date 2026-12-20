# Detector options for a commercial CCTV appliance

Research checked **20 December 2026**. This is a source and artifact audit. Hardware latency and CCTV event recall require measurements on the target appliance. LibreYOLO documentation currently identifies itself as **v1.8.0**. Frigate compatibility below is checked against **v0.17.2**, source commit `3d4dd3ac4b00e7257bd3412608a783001d7d77ed`.

## Direct answer

LibreYOLO has real publisher-hosted ONNX files under permissive model licenses. Start the smallest Apache baseline with **LibreYOLOXn**, compare **LibreYOLO9t** under MIT, and include **LibreDFINEn** and **LibreRFDETRn** as modern accuracy candidates. These are different model families with different preprocessing and output contracts. Successful ONNX loading alone does not establish correct detections or Frigate compatibility.

LibreYOLO is an [MIT library](https://github.com/LibreYOLO/libreyolo/blob/9950423b8a13cf6b4e29b729e8d83130f6331f9c/LICENSE). Each pretrained checkpoint has its own provenance and terms. The publisher separately declares [YOLOX code and weights Apache-2.0](https://www.libreyolo.com/docs/models/yolox) and [its MultimediaTechLab YOLOv9 code and weights MIT](https://www.libreyolo.com/docs/models/yolov9). Preserve checkpoint LICENSE, NOTICE, source revision, and attribution with each shipped artifact.

## Exact available artifacts

The links below address immutable Hugging Face revisions. Bytes and SHA-256 values were retrieved from the model repositories' LFS metadata using `https://huggingface.co/api/models/LibreYOLO/MODEL?blobs=true`. Hashes identify the ONNX bytes, independently of the Git revision. The YOLOXn and YOLO9t files were also downloaded and their hashes independently verified on this machine. The other three values are publisher LFS metadata and await a local download check.

| Publisher artifact | Declared weights license | Bytes | Evaluation role |
| --- | --- | ---: | --- |
| [LibreYOLOXn.onnx](https://huggingface.co/LibreYOLO/LibreYOLOXn/resolve/cb2fa4e7bc48d46d2433cd9cdf5de6bcef181637/LibreYOLOXn.onnx) | Apache-2.0 | 3,775,295 | Smallest audited Apache baseline, older YOLOX architecture |
| [LibreYOLO9t.onnx](https://huggingface.co/LibreYOLO/LibreYOLO9t/resolve/d02ae13f7cbad3586413eac6ce158a7b24c6584d/LibreYOLO9t.onnx) | MIT | 8,451,972 | Compact 2024 architecture, measure CPU and Intel GPU |
| [LibreDFINEn.onnx](https://huggingface.co/LibreYOLO/LibreDFINEn/resolve/e1472bd990b4ecc8afcdbcd4c498a868a98f20d4/LibreDFINEn.onnx) | Apache-2.0 | 15,689,685 | D-FINE nano, COCO-only checkpoint |
| [LibreRTMDett.onnx](https://huggingface.co/LibreYOLO/LibreRTMDett/resolve/60502b1c0b202b44ad06f9796267379e4eeacaae/LibreRTMDett.onnx) | Apache-2.0 | 22,379,817 | Convolutional alternative, parser integration needed |
| [LibreRFDETRn.onnx](https://huggingface.co/LibreYOLO/LibreRFDETRn/resolve/9bf08bf251935de9dbd30e83625c6a6e2a3c11d6/LibreRFDETRn.onnx) | Apache-2.0 | 108,050,217 | Modern transformer accuracy candidate, larger memory demand |

```text
LibreYOLOXn.onnx
  revision cb2fa4e7bc48d46d2433cd9cdf5de6bcef181637
  sha256   fce5d133a5518fe0af8fcbd7daf5936361d174def01304da03bfba303ef4fa5e
LibreYOLO9t.onnx
  revision d02ae13f7cbad3586413eac6ce158a7b24c6584d
  sha256   6956ca35e4429f92609b68e2599df2ebb2dd0ccecb526341b1268f84d96eb527
LibreDFINEn.onnx
  revision e1472bd990b4ecc8afcdbcd4c498a868a98f20d4
  sha256   87c4deb2592f41c1c6fb29fca52323f3305740656ef031394e894b1ccb590dc0
LibreRTMDett.onnx
  revision 60502b1c0b202b44ad06f9796267379e4eeacaae
  sha256   a6f06381c68334f09e134d8ca7e062f4e756eaf662bb110752e80b7290470b5e
LibreRFDETRn.onnx
  revision 9bf08bf251935de9dbd30e83625c6a6e2a3c11d6
  sha256   ba05ca2f78c89b763e96dd87fc06f9c608d9c70089ac72fac7c62a8050fc4e95
```

Pinned model cards record upstream conversions and licensing: [YOLOXn](https://huggingface.co/LibreYOLO/LibreYOLOXn/blob/cb2fa4e7bc48d46d2433cd9cdf5de6bcef181637/README.md), [YOLO9t](https://huggingface.co/LibreYOLO/LibreYOLO9t/blob/d02ae13f7cbad3586413eac6ce158a7b24c6584d/README.md), [DFINEn](https://huggingface.co/LibreYOLO/LibreDFINEn/blob/e1472bd990b4ecc8afcdbcd4c498a868a98f20d4/README.md), [RTMDett](https://huggingface.co/LibreYOLO/LibreRTMDett/blob/60502b1c0b202b44ad06f9796267379e4eeacaae/README.md), [RFDETRn](https://huggingface.co/LibreYOLO/LibreRFDETRn/blob/9bf08bf251935de9dbd30e83625c6a6e2a3c11d6/README.md).

## Download and verify the smallest Apache file

Example for Linux. This downloads the already exported model and its notices. It does not require installing LibreYOLO or PyTorch on a deployed appliance.

```bash
mkdir -p models/libreyolox-nano
curl --fail --location --retry 3 \
  'https://huggingface.co/LibreYOLO/LibreYOLOXn/resolve/cb2fa4e7bc48d46d2433cd9cdf5de6bcef181637/LibreYOLOXn.onnx' \
  --output models/libreyolox-nano/model.onnx
printf '%s  %s\n' \
  'fce5d133a5518fe0af8fcbd7daf5936361d174def01304da03bfba303ef4fa5e' \
  'models/libreyolox-nano/model.onnx' | sha256sum --check -
curl --fail --location \
  'https://huggingface.co/LibreYOLO/LibreYOLOXn/resolve/cb2fa4e7bc48d46d2433cd9cdf5de6bcef181637/LICENSE' \
  --output models/libreyolox-nano/LICENSE
curl --fail --location \
  'https://huggingface.co/LibreYOLO/LibreYOLOXn/resolve/cb2fa4e7bc48d46d2433cd9cdf5de6bcef181637/NOTICE' \
  --output models/libreyolox-nano/NOTICE
```

For a new export, the [official YOLOX export documentation](https://www.libreyolo.com/docs/models/yolox) supports ONNX. An example is `LibreYOLO("LibreYOLOXn.pt").export(format="onnx", imgsz=416)`. Pin the exporter source and dependencies and record a new output hash. A re-export is a new artifact with potentially different outputs.

The downloaded YOLOXn graph has float32 input `images: [batch, 3, 416, 416]` and one flattened output `[batch, 3549, symbolic_channels]`, with metadata `nc=80`. YOLO9t has float32 input `[batch, 3, 640, 640]` and one output with symbolic trailing dimensions. Both artifacts identify their exporter as **LibreYOLO 1.2.0.dev0**, FP32. Current 1.8.0 docs are newer than these exact files. The symbolic output dimensions require runtime inspection and numerical comparison.

## Preprocessing and Frigate integration

The audited LibreYOLO source is `LibreYOLO/libreyolo@9950423b8a13cf6b4e29b729e8d83130f6331f9c`.

- **YOLOX:** source RGB image, aspect-preserving resize with PIL bilinear, truncate resized dimensions to integers, paste at the top left of a gray 114 canvas, convert RGB to **BGR**, float32 **0–255**, NCHW. Native nano input documented as 416. [Exact preprocessing source](https://github.com/LibreYOLO/libreyolo/blob/9950423b8a13cf6b4e29b729e8d83130f6331f9c/libreyolo/preprocess/yolox.py#L18-L55).
- **Raw YOLOX heads:** strides 8/16/32, grid offset 0, decode centers and exponentiate box dimensions, multiply objectness and class probability, then apply class-aware NMS and undo resizing. Inspect the actual exported graph before applying this decoder because an exporter can fold parts of decoding into ONNX. [Exact postprocessing source](https://github.com/LibreYOLO/libreyolo/blob/9950423b8a13cf6b4e29b729e8d83130f6331f9c/libreyolo/postprocess/yolox.py#L59-L98).
- **YOLO9:** RGB, float32 **0–1**, its own letterbox metadata and output handling. The YOLOX normalization and parser are incompatible. [Preprocessing source](https://github.com/LibreYOLO/libreyolo/blob/9950423b8a13cf6b4e29b729e8d83130f6331f9c/libreyolo/preprocess/yolo9.py#L18-L60).

Frigate v0.17.2 has ONNX dispatch for `yolox`, `yolo-generic`, `dfine`, and `rfdetr`. Its YOLOX branch passes the first output into its own decoder. D-FINE uses an additional `orig_target_sizes` input. These interfaces must match the selected export exactly. [Pinned ONNX plugin](https://github.com/blakeblackshear/frigate/blob/3d4dd3ac4b00e7257bd3412608a783001d7d77ed/frigate/detectors/plugins/onnx.py#L54-L100). OpenVINO also implements family-specific paths. [Pinned OpenVINO plugin](https://github.com/blakeblackshear/frigate/blob/3d4dd3ac4b00e7257bd3412608a783001d7d77ed/frigate/detectors/plugins/openvino.py).

Validate input/output names, tensor dimensions, dtype, layout, resize policy, label IDs, confidence transformation, and NMS against the publisher runtime on identical images. In particular, COCO 80 contiguous labels and COCO 91 sparse labels cannot be interchanged. Any YAML for these artifacts remains experimental until this comparison passes. [Frigate detector documentation](https://docs.frigate.video/configuration/object_detectors/).

## Accuracy evidence and recent alternatives

| Candidate | Evidence | Interpretation |
| --- | --- | --- |
| YOLOX nano | LibreYOLO reports 0.91M parameters, 416 input, 28.8 AP on **500** COCOval images | Cheap baseline. The underlying architecture is 2021, despite a recent wrapper |
| LibreYOLO9t | LibreYOLO reports 2.04M parameters, 640 input, 41.8 AP on **500** COCOval images | Worth measuring as compact permissive 2024 alternative |
| D-FINE nano | Upstream reports 4M parameters, 42.8 AP, 2.12 ms on **T4, FP16, TensorRT 10.4, batch 1** | Official release November 2024. CPU/iGPU results still unknown |
| RF-DETR nano | Upstream table reports 30.5M parameters, 384 input, 48.4 COCO AP | Modern accuracy candidate. Nano naming does not imply the smallest RAM use |

Sources: [YOLOX metrics](https://www.libreyolo.com/docs/models/yolox), [YOLOv9 metrics](https://www.libreyolo.com/docs/models/yolov9), [D-FINE upstream benchmark](https://github.com/Peterande/D-FINE#model-zoo), [RF-DETR upstream benchmark](https://github.com/roboflow/rf-detr#models). Dataset sizes, resolutions, exports and devices differ, so these rows are discovery evidence and do not establish an appliance ranking.

The official D-FINE checkpoint card identifies **COCO-only** nano weights. Upstream explicitly cautions that Objects365 pretrained checkpoints can carry additional dataset conditions. Prefer the audited nano artifact for the initial commercial evaluation. [D-FINE license caveat](https://github.com/Peterande/D-FINE#model-zoo).

The latest small RF-DETR **Atto/Femto/Pico detection** models are under **PML 1.0** and require the publisher's enterprise add-on for commercial self-hosting. Nano/Small/Medium/Large detection remain publisher-declared Apache-2.0. [RF-DETR license and model table](https://github.com/roboflow/rf-detr#license).

**DEIMv2**, **EdgeCrafter 2026**, and **H2-DETR**, released 10 December 2026, are current research candidates but their audited upstream licenses restrict commercial use and require separate terms for a sold appliance. Do not infer Apache licensing from framework integrations or older forks. Exact licenses: [DEIMv2](https://github.com/Intellindust-AI-Lab/DEIMv2/blob/50b1f3e0db2a748d9bf3bd7a75a471abbbac9083/LICENSE.md), [EdgeCrafter](https://github.com/Intellindust-AI-Lab/EdgeCrafter/blob/d9e9427f51d5cbe821b722cc835a03973fa9ffc1/LICENSE.md), [H2-DETR](https://github.com/Intellindust-AI-Lab/H2-DETR/blob/decdc730f7b0a711d5f36fcd1bb0b4713b73b694/LICENSE.md). [H2-DETR release and model results](https://github.com/Intellindust-AI-Lab/H2-DETR).

## Benchmark handoff

Measure the four primary candidates on the same held-out CCTV clips using correct family preprocessing. Include daylight, infrared, glare, rain, insects, occlusion, small distant people, motorcycles, and crowded scenes. Record person/vehicle event recall, false alerts per camera-hour, missed-event duration, p50/p95 end-to-end latency, CPU utilization, GPU utilization, resident memory, wall power, and thermals after sustained load. Camera count capacity must include decoding, motion, tracking, storage and simultaneous activity.

Start with publisher FP32/FP16 baselines. INT8 requires representative calibration and a separate quality comparison. Neither quantization nor lowering image resolution is automatically lossless. Keep the recording stream unchanged while evaluating inference changes. This research provides reproducible sources and available artifacts. It does not certify any model as detecting every event or promise a best model before target-device and site-quality measurements.

## Measurements that change the pilot shortlist

The [42 ONNX trials](benchmarks/detector-lab.json) cover ten detectors on a shared laptop. CPU and GPU paths use different quotas. Of 57 labelled people in 24 public COCO images, 26 were under 64 pixels tall. The latency values include preprocessing and postprocessing, exclude video capture and tracking, and use 72 warm measurements. On Intel UHD, the reported OpenVINO FP16 hint gave these three practical test cases.

| Test case | Model | p95 ms | People / small | False positives |
|---|---|---:|---:|---:|
| Near doorway | YOLOX Nano | 10.27 | 25 / 1 | 1 |
| Distant approach with limited false alerts | RTMDet Tiny | 38.73 | 32 / 7 | 2 |
| Review with a human | D-FINE Nano | 44.89 | 42 / 12 | 15 |

RTMDet Tiny improved median time by 31.9% compared with its FP32 hint and preserved the observed matches. Four overlapping crops plus the full image approximately doubled the small matches for DEIMv2 Nano from 5 to 10, but its p95 rose to 220.89 ms with 11 false positives. Keep this a review experiment. A post-hoc confidence increase on DEIMv2 Pico from 0.50 to 0.60 eliminated two false positives on the tuning half, then lost a person on the separate check half.

These are shortlisting results on the i7-14700HX's Intel UHD. They cannot be used as N150 throughput or incident recall. The [isolated stream fixture](../scripts/frigate-smoke/README.md) retains its existing YOLOv9 Tiny 320 detector. To try a different export in the product, first validate its resize, labels, box format, NMS and threshold semantics against the reference output, then run the [paired physical qualification](field-qualification.md) and measure alerts per camera-hour.
