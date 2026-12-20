# Tracking and event research beyond detector selection

Research checked on **20 December 2026**. This guide covers papers and publisher repositories from 2024–2026. All numerical results below are published results. No tracker, anomaly model or physical Pi/N150 performance measurement was made for this document. Compatibility must be checked against the deployed Frigate 0.17.2 image because the linked Frigate documentation is rolling documentation.

The useful expansion is from boxes to events. LibreYOLO can supply detections, while association, zone history, object persistence and clip review answer different questions. Keep the detector comparison in [detector-options.md](detector-options.md), then evaluate the following layers against labelled events before enabling customer alerts.

## What the Frigate baseline already provides

[Frigate zones](https://docs.frigate.video/configuration/zones/) support dwell time and object-specific zone membership. [Stationary tracking](https://docs.frigate.video/configuration/stationary_objects/) reduces repeated inference while continuing periodic checks. [Explore](https://docs.frigate.video/usage/explore/) exposes significant object moments and the associated recording. Reuse these capabilities for entry, restricted-area dwell and parked-vehicle state before adding another inference process. Their configuration and event behavior should be replay-tested on the pinned version.

An abandoned-item event needs additional evidence. A useful proposed state machine observes an item arriving, remaining still, the associated person leaving, an absence interval and persistence verification. A stationary box alone cannot establish abandonment. Include occlusion, cleaning, moved furniture, exposure changes, bags carried through the scene and returning owners as negative cases. Preserve the original clip around every transition so a person can check the evidence.

## Recent single-camera association candidates

Scores depend on the detector, training data and evaluation protocol. MOT17, MOT20 and DanceTrack contain different scenes. Compare trackers with identical saved detections before changing both detector and association together.

| Candidate | Published evidence | Implementation and terms | Fit to investigate |
| --- | --- | --- | --- |
| **UCMCTrack**, AAAI 2024 | Publisher implementation reports MOT17 HOTA **65.8**, IDF1 **81.0**, and MOT20 HOTA **62.8**. Uses ground-plane projection, motion filtering and assignment without appearance embeddings. | [Official repository at 7851a490](https://github.com/corfyi/UCMCTrack/tree/7851a49078a6666725d1bda670f0046fcc0d715f), MIT code. Detector weights carry separate terms. | First motion-only challenger for CPU overhead. Camera calibration and non-planar ground must be evaluated. No N150/Pi timing established. |
| **TrackTrack**, CVPR 2025 | Paper reports MOT17 HOTA **67.1**, IDF1 **83.1**, MOT20 HOTA **65.7**, and DanceTrack HOTA **66.5**. | [Paper, tables 1–3](https://openaccess.thecvf.com/content/CVPR2025/papers/Shim_Focusing_on_Tracks_for_Online_Multi-Object_Tracking_CVPR_2025_paper.pdf), [official implementation at ee7f1c5f](https://github.com/kamkyu94/TrackTrack/tree/ee7f1c5fcbdcac48ed8bfab38d52c0006bf304da), MIT code, separate YOLOX/FastReID artifacts. | Accuracy challenger where occlusion breaks event continuity. Measure detection, embedding extraction and association separately. |
| **FastTracker**, August 2025 preprint | Reports MOT17 HOTA **66.4**, IDF1 **82.0**, MOT20 HOTA **65.7**, plus a benchmark with **800k** annotations and **nine** object classes. | [Preprint](https://arxiv.org/abs/2508.14370), [implementation at d35eeda1](https://github.com/Hamidreza-Hashempoor/FastTracker/tree/d35eeda120981c7138b70d13f87bcb4f9fbcbe52), MIT code. | Alternative occlusion handling and road-scene priors. Verify suitability for fixed shop cameras and the exact detector/re-identification weights. |

The [TrackTrack reproduction issue](https://github.com/kamkyu94/TrackTrack/issues/3) records score differences and a maintainer response pointing to detector variation and released detection results. This is a reason to retain prediction files, environment versions and evaluation code with each experiment. Association-only FPS omits expensive detection and appearance extraction.

## Cross-camera tracking needs a separate test

The [2024 AI City Challenge overview](https://arxiv.org/abs/2404.09432) describes camera matrices, 3D annotation and online tracking evaluation. A [2024 geometric-consistency and state-aware re-identification system](https://openaccess.thecvf.com/content/CVPR2024W/AICity/papers/Xie_A_Robust_Online_Multi-Camera_People_Tracking_System_With_Geometric_Consistency_CVPRW_2024_paper.pdf) reports **67.2175 HOTA**. These results depend on calibrated multi-view scenes.

The [2025 challenge](https://arxiv.org/abs/2508.13564) expands to multiple classes and 3D perception. A [2025 point-cloud and re-identification system](https://openaccess.thecvf.com/content/ICCV2025W/AICity/papers/Lee_Multi-Camera_3D_Object_Tracking_via_3D_Point_Clouds_and_Re-Identification_ICCVW_2025_paper.pdf) reports **69.91 3D HOTA**. Neither score establishes performance on arbitrary uncalibrated shop cameras, nor is either directly comparable with single-camera MOT17 HOTA.

A practical experiment should begin with two known neighboring cameras, synchronized timestamps and a map of feasible transitions. Record ambiguous handoffs as uncertain, including similar uniforms, crowds, time offsets and blind spots. Evaluate identity switches, false merges and missed transitions. An appearance match is insufficient to identify a named person. The cited papers establish research techniques, while code, weight rights and runtime compatibility still require their own artifact audit.

## Recent anomaly and event-scoring models

| Candidate | Published numerical evidence | Release state and implication |
| --- | --- | --- |
| **VadCLIP**, AAAI 2024 | **84.51 AP** on XD-Violence and **88.02 AUC** on UCF-Crime. | [Official paper](https://arxiv.org/abs/2308.11681) and [Apache-2.0 implementation at c41067f0](https://github.com/nwpu-zxr/VadCLIP/tree/c41067f07d252efcda18008bea367886070c33b0). Uses extracted CLIP features. Measure the image encoder as part of the complete pipeline. The arXiv submission dates to 2023, with the conference publication in 2024. |
| **UniVAD**, WACV 2026 publisher release | Repository reports ShanghaiTech micro/macro values **89.3/91.5** and UBnormal **79.3/90.1**, before its additional-augmentation variant. | [Pinned release at 610833da](https://github.com/kkIIun/UniVAD/tree/610833daff344c48e3ba2e21652c74431b3fcfbf) combines skeleton, local and global features. README claims MIT but the inspected root contains no referenced LICENSE file. Confirm executable artifact and dataset rights before product use. The README table labels Micro/Macro without fully defining the metric there. |
| **SAAF**, October 2026 preprint, marked accepted WACV 2027 | Reports **92.07 AUC-ROC** on XD-Violence and **44.95 amortized FPS**, using **one A100 40 GB**, stride-16 sampling and batched processing. | [Paper, computation table 3](https://arxiv.org/html/2610.32486v1#S5), [code snapshot at 7b35e25f](https://github.com/kdawoud91/SAAF/tree/7b35e25f9bd0095d50aec36962016a0b4dd21e60). Uses CLIP, Qwen3-VL-8B, Qwen2.5-7B and VideoLLaMA3-7B. No root license was found in the inspected snapshot. Its delta/drift gating is a useful research idea for allocating optional review work. |

AP and AUC-ROC measure different properties and must retain their names in comparisons. None of these published figures supplies a customer false-alert rate, an incident recall guarantee or an 8 GB GPU throughput measurement.

Two further leads illustrate why repository inspection matters. [RefineVAD, AAAI 2026](https://github.com/VisualScienceLab-KHU/RefineVAD/tree/bfedc9e5bb2c171bf5a4b253a3fa51ec2ae13e47) publishes training/evaluation code and an RTX A5000 reproduction configuration using pre-extracted features, with no root license found. [SEEK-VAU, NeurIPS 2026](https://github.com/MingheWang/SEEK-VAU/tree/b72a6d625b53e957a34939b47d010bc13d897609) declares Apache-2.0 and describes evidence acquisition with Qwen3-VL-8B. Its inspected root contains README, assets and LICENSE, while the README references entry points and future data links. Treat executable release completeness as unresolved. A title, abstract or license badge does not verify runnable inference.

## Abandoned objects need task-specific data

The [RAOD publisher benchmark](https://github.com/UnicomAI/UnicomBenchmark/blob/dd67c6f9fd82d848fe719c57ec5c91683ec6d1d8/RAODBench/README.md) describes **557 sequences** and **18,953 pixel-labelled images** from highway cameras. The [2024 paper](https://doi.org/10.1109/ACCESS.2024.3407955) evaluates detection, segmentation and anomaly methods. Its table 3 reports YOLOv8m mAP50–95 increasing from **0.446 to 0.492** with extended boxes. This suggests an experiment on context crops around tiny objects. It does not establish a universal gain.

The paper conclusion instead states **18,891 images**, so dataset counts need reconciliation against a downloaded release. No explicit dataset license was found in the inspected publisher folder. The paper's CC BY-NC-ND notice does not establish the dataset's training or redistribution terms. Use RAOD as a research lead while obtaining an explicit dataset-use grant and collecting representative authorized shop footage for product evaluation.

## Constraints for Pi and Intel N150 appliances

[Intel specifies N150](https://www.intel.com/content/www/us/en/products/sku/241636/intel-processor-n150-6m-cache-up-to-3-60-ghz/specifications.html) as four cores/four threads, a 6 W processor base power, up to 16 GB memory, 24 graphics execution units and Quick Sync Video. Base power is a processor specification. Measure complete box power, storage and cooling under mixed recording and analytics loads. Prefer a motion-only association experiment first, then measure whether per-object embeddings justify their extra cost.

[Frigate recommends hardware decoding](https://docs.frigate.video/configuration/hardware_acceleration_video/) and documents that explicitly configured hardware acceleration has no CPU fallback. Verify the actual camera codec, driver and FFmpeg path. A detector benchmark does not establish decode capacity. Keep the recorder and optional event scorer on separate resource budgets so bursts of review work cannot starve recording.

[Raspberry Pi documents 13/26 TOPS AI HAT+ options and a distinct 40 TOPS AI HAT+ 2](https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html). [Frigate's hardware guide](https://docs.frigate.video/frigate/hardware/) specifically documents Hailo-8/8L with Pi 5. Validate the exact accelerator, driver and compiled model, including any conversion accuracy change. A LibreYOLO ONNX file cannot be assumed to run unchanged on Hailo. TOPS does not establish camera count or recording throughput.

## Proposed acceptance experiments

1. Replay identical detections through the existing tracker and one motion-only challenger. Score HOTA, IDF1, identity switches, processing p95 and memory against hand-labelled tracks.
2. Label complete events with onset and end times. Include a night shift, crowds, rain/reflections, camera movement, reconnects and empty periods. Score incident recall, false alerts per camera-hour, alert delay and exact newly missed incidents.
3. Keep full recording independent of the optional scoring queue. Log queue delay, skipped analytics work and retained clip intervals. Test overload and restart recovery as well as steady throughput.
4. Compare optional embedding sampling or clip review against the full event baseline. Sampling can miss brief events, so promote a configuration only after checking each changed event outcome and critical region.
5. Test every sold camera count with the real codec/resolution and a busy scene. For 1–128 cameras and beyond, retain measured per-node limits and partition recordings and analytics across nodes when required. No fixed per-box camera count follows from the cited papers.

This document contributes a source-backed experiment shortlist. Implementations, physical appliance qualification and representative event accuracy remain separate work with measured acceptance results.
