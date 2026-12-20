# Selecting an analytics host

Start with the [India price and device comparison](low-cost-compute.md), [recorder and drive constraints](storage-market.md) and [wiring plan](wiring.md). Reusing an adequate NVR and disk saves a second archive. Sites needing only the recorder's native functions can avoid an extra computer altogether. CCTV Edge currently targets Linux on Intel integrated graphics for OpenVINO. A used mini PC, N100 and N150 are candidates to qualify. An RTX is unnecessary for the tested recording and alert path.

## Size each job separately

1. Record the camera main stream without re-encoding. Confirm recording fidelity and exported playback before changing any camera settings. The low-resolution substream can save decoder work at the cost of small-object detail and snapshot resolution.
2. Decode the detection stream. [Five synthetic feeds](streams.md#five-camera-decoder-trials) exposed HEVC failures with VAAPI on Ubunex. Software decoding of the substreams worked after startup. Confirm the proposed hardware, driver and actual streams together. No fixed camera count follows from CPU model alone.
3. Measure object detection separately from decode, tracking and the web gateway. Multiple regions can run detection within a frame. The number of cameras times the configured FPS is an input frame rate. It is not a bound on detector calls.
4. Budget live grid, evidence conversion and backfill at the same time. Validate H.264 compatibility for direct browser delivery before enabling the opt-in path. Keep high resolution on demand. Test during replay and export while the scene is busy.
5. Price RAM, cooling, supported disk attachments, standby power, UPS and support. A Pi with software codecs or an accelerator needs a separate hardware profile and full-stack trial. See the [Pi evidence and constraints](low-cost-compute.md). Measure AC input at idle and full load, including disks and networking.

## Inspect a pilot

Run the script against a live local Frigate instance or a saved stats file.

```sh
python3 scripts/sizing.py --stats stats.json
python3 scripts/sizing.py
```

Treat timing ratios as hypotheses for screening hardware. They cannot predict memory pressure, simultaneous motion, decoder crashes, thermal throttling or tail latency. Check the [Frigate hardware guide](https://docs.frigate.video/frigate/hardware/) and [test a capture](frigate-pilot-acceptance.md). Validate on the device being sold at startup, in steady operation and after controlled power/network recovery. Test the entire promised retention window and a representative workload before certifying a site.
