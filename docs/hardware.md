# Hardware: what to run it on

Decision (October 2026): the target is a small Intel mini PC with an N150 or newer CPU, running the current configuration unchanged. An N100 is the minimum. A Raspberry Pi 5 with a Hailo accelerator is not the target; the reasons are below.

## Why an Intel mini PC

The stack leans on three hardware jobs:

1. Object detection: YOLOv9-tiny at 320x320 through OpenVINO on the integrated GPU.
2. Video decoding: eight H.265 camera streams, decoded with Intel Quick Sync.
3. Video encoding: go2rtc converts the H.265 streams to H.264 for the browser, also on Quick Sync.

An N100 or N150 mini PC has all three in the same chip, so nothing in the repository changes between the laptop it runs on today and the box it will run on. Frigate's own hardware guide recommends the same class of machine (the Beelink EQ13 with an N100), and its measured numbers for this model are:

| GPU | YOLOv9-tiny, 320 | Note |
|---|---|---|
| Intel N150 | ~16 ms | |
| Intel N100 | the small variant at ~30 ms | one detector instance only |
| Intel Iris Xe | ~6 ms | |

Eight cameras at 3 detection frames a second is at most 24 inferences a second, and Frigate only runs the detector on frames with motion. At 16 ms that is under 40% of the detector even with motion on every camera at once.

What to buy: an N150 (or N100) mini PC with 16 GB of memory and an NVMe drive. Two network ports are useful for keeping the cameras on their own network. Avoid the Beelink EQ14, which Frigate's guide lists as having compatibility problems. Expect 6 to 10 W at idle.

## Why not a Raspberry Pi 5

- Detection would be fine: a Hailo-8L runs YOLOv9-tiny at 320 in about 18 ms, and Frigate supports it.
- Decoding is the first problem: the Pi 5 decodes H.265 in hardware (with `-hwaccel drm`, reliably on Raspberry Pi OS Bookworm) but has no H.264 decoder, and its CPU cannot decode eight 1080p streams for detection. Detection would have to move to the substreams.
- Encoding is the real problem: the Pi 5 has no video encoder at all. The browser live view depends on converting H.265 to H.264, which on the Pi means software x264, enough for about one 1080p stream and not for the grid. The only way round it is to set every camera to H.264 on the recorder.
- It would also need a second set of Frigate templates, a compiled model, driver and PCIe setup, and it costs about the same as the mini PC once the accelerator, drive, case and power supply are added.

## Checking the sizing before buying

Frigate reports what the current machine is doing. Run the sizing script on the laptop while all cameras are connected and there has been some activity:

```bash
./scripts/sizing.py
```

It reads Frigate's `/api/stats` through `docker exec` and prints the detector's inference time and utilisation, each camera's decoding cost, and an estimate of the same load on an N100, an N150 and an Iris Xe GPU using the ratios from Frigate's hardware table. If the estimated detector utilisation on the N150 stays well under 100% and the summed ffmpeg CPU stays under the number of cores, the box will cope. To read a saved stats file instead:

```bash
./scripts/sizing.py --stats stats.json
```

The estimate scales inference time only; decoding and encoding on an N150 are hardware jobs with headroom for eight 1080p streams, as Frigate's guide and community reports show.
