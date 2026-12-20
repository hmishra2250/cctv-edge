# Choose CPU, GPU or a separate inference accelerator

Run the local inventory on the intended Linux host before buying an accelerator or changing Frigate. The script uses Python's standard library and reads Linux sysfs, device access, CPU model and RAM. It omits camera addresses, USB serials and credentials. It does not contact cameras, change services or load models.

```sh
python3 scripts/hardware_probe.py > /tmp/cctv-hardware.json
```

PCI IDs, bound drivers and device nodes supply hardware evidence. The report associates each render node with its actual vendor, so `renderD128` is never assumed to be Intel. An accessible node produces a trial candidate. A blocked node remains visible in the inventory. An NPU candidate requires a driver/device signal. A processor's marketing name alone supplies no NPU proof. Inventory inside a container sees only the devices and sysfs exposed there. No observed NPU does not establish that one could never be installed or enabled.

Optional runtime discovery uses an existing Python environment. It imports OpenVINO and ONNX Runtime in a subprocess with a 25-second limit and reports enumerated devices/providers or explicit import errors. It can wake accelerators. It installs nothing and compiles no model.

```sh
python3 scripts/hardware_probe.py --runtime --python /path/to/existing/python
```

A `runtime-listed` status establishes discovery in that Python environment. Verify discovery again inside the intended Frigate image. Model compilation and provider selection require a separate execution check.

## Candidate processing arrangements

| Observed equipment | Detection trial | Decode trial | Practical comparison |
| --- | --- | --- | --- |
| CPU alone | Compatible OpenVINO CPU runtime on supported platforms, or CPU detector baseline | Software | Establish CPU utilization, queue delay and event quality before buying hardware. |
| Intel GPU | OpenVINO GPU | VAAPI or codec-specific QSV | Compare combined memory traffic and heat against software decode. |
| NVIDIA GPU | ONNX through the matching `-tensorrt` image | NVIDIA media engine or Intel GPU if present | Measure idle cost and contention with the model lab. |
| Intel NPU | OpenVINO NPU | Separate GPU or software | Require compatible host firmware, runtime and accel-node mapping. |
| Coral USB/PCIe | EdgeTPU-compiled model | Separate GPU or software | Include accelerator, enclosure and transport costs. |
| Hailo-8/8L | Matching HEF and Hailo detector | Separate GPU or software | Compare the complete appliance cost with a used Intel host. |
| AMD XDNA / Rockchip | Community integration with compatible model and runtime | Qualify independently | Confirm board and image support before procurement. |

OpenVINO CPU/GPU/NPU, ONNX on NVIDIA, Coral and Hailo paths are described in the [current Frigate detector guide](https://docs.frigate.video/configuration/object_detectors/). XDNA uses a community sidecar. A separate inference accelerator does not replace video decode. Model formats, input layouts, labels and compiled artifacts differ across backends.

Frigate's [decoder guide](https://docs.frigate.video/configuration/hardware_acceleration_video/) documents `preset-vaapi`, codec-specific Intel QSV presets and `preset-nvidia`. Explicit hardware decode has no automatic software fallback. A capability listed by the driver needs a source-codec test. Previous [Ubunex HEVC trials](streams.md#five-camera-decoder-trials) failed with VAAPI, so changing that deployment requires fresh evidence.

The repository pins Frigate **0.17.2**. Its [OpenVINO plugin](https://github.com/blakeblackshear/frigate/blob/v0.17.2/frigate/detectors/plugins/openvino.py) passes the configured device into the model runner. Current documentation can describe newer firmware and images. Keep the pinned image, runtime, device mapping and exact model together in the test record. The default Compose file exposes only its selected Intel render node. Changing an inference device string does not expose an absent accelerator to that container.

## Choose on measured quality and total cost

1. Keep an unchanged original recording as the reference. Measure software decode and the current detector on a fixed replay first. Compare possible decoder backends with the same source and frame coverage using [the decoding harness](../scripts/bench_decode.py). Check pixel equality where the output formats match, timestamps, missing intervals and error logs. Equal pictures from the frames delivered do not establish complete time coverage.
2. Change only the inference device while preserving weights, preprocessing, precision, confidence, input size and event rules. Compare per-box predictions where available and [labelled event matches](acceptance.md#measuring-event-quality). If conversion changes precision, treat its quality as a new experiment.
3. Measure the combined pipeline during motion, recording, live grid, backfill and export. Record camera source FPS, processing FPS, skipped frames, detector queue delay, inference distribution, memory, temperature and wall power. Size by this workload rather than an accelerator's TOPS rating.
4. Test any substream, motion gate, mask, crop or lower FPS separately against the same labelled replay. These can reduce the evidence available to detection. Add a high-resolution second pass for a documented miss only after measuring its new false alarms and compute cost. No finite benchmark proves detection of every future event.
5. Quote the smallest tested arrangement that meets agreed incident recall, false alarms, delay and retention. Include the existing NVR, disks, UPS, cooling and support. Retain original video independently of analytics availability. Publish the observed limits with the quote.

For isolated tests use a disposable configuration and the [pilot acceptance procedure](frigate-pilot-acceptance.md). The inventory proposes choices and does not rewrite Compose, migrate the deployment or restart cameras.
