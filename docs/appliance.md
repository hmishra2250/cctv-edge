# Qualifying a camera appliance

**Build the first new pilot around an Intel N150, 16 GB RAM, 512 GB system SSD, wired Ethernet and Intel integrated graphics.** Keep a working NVR and its surveillance disks for primary recording. Budget for a UPS, network switch, correct cameras, mounts and installation. Run the dashboard, motion processing and rules on the CPU. Start with software decode of the low streams and compare OpenVINO on the integrated GPU against CPU inference. Omit a separate accelerator from the first bill of materials. A compatible existing recorder alone may suffice for archive-only customers.

The [Indian sourcing comparison](appliance-sourcing.md) puts the assembled Skullsaints Ash at ₹38,999 and a used M720q i5-8500T with 8 GB / 256 GB at ₹21,900 before resolving delivered price and applicable charges. Qualify the refurbished machine separately for a budget package. Neither machine was physically benchmarked here. Firmware support, RAM, wall power, warranty work and spare units affect lifetime cost. These are host prices only. Verify the exact variant, warranty and delivered price before quoting.

Use the [physical machine checklist and paired replay checker](field-qualification.md) for every hardware change. Start with the [isolated stream test](../scripts/frigate-smoke/README.md) before making a site connection.

## What ran

Two isolated runs on an **i7-14700HX** laptop, pinned Frigate 0.17.2, same YOLOv9 Tiny 320 model, 2 CPU cores of quota, 3 GiB container limit, five looping synthetic cameras, software decode and 3 FPS detection target. The GPU is Intel UHD. The RTX 4070 was excluded from both Frigate containers. Synthetic source preparation on the host uses an Intel render node, even in the CPU-only container trial. The model comparisons in [detector options](detector-options.md) are a separate workload.

| OpenVINO target | Elapsed | Median detector | Minimum processed FPS per feed | Maximum sampled skip rate | Highest CPU sample |
|---|---:|---:|---:|---:|---:|
| CPU | 165.04 s | 26.25 ms | 3.00 | 0 | 86 °C |
| Intel GPU | 162.01 s | 8.43 ms | 2.94 | 0.12 FPS | 80 °C |

The GPU's first three polls included skips. In the subsequent twelve polls all five feeds on both configurations processed at least 3 FPS with zero reported skips. These are sampled rates. The GPU detector was 3.1× faster on this run, while CPU had cleaner startup. Neither result establishes sustained throughput, event recall or an N150 camera limit. The runs captured CPU package temperature. No integrated-GPU temperature was reported.

### How much of the exported evidence matched?

The [CPU report](benchmarks/appliance-cpu.json) covers 1,050 frame positions in five 14-second clips. The [Intel graphics report](benchmarks/appliance-gpu.json) covers 1,035 in four 14-second clips and one 13-second clip. **All 2,085 frame positions matched the original synthetic loop in decoded pixels, sequence and relative timestamps from the join point.** Duplicate files share a decode. These are repeated frames from a 90-frame test loop, not 2,085 distinct scenes. The events were manually requested, so this checks the export path only.

The shorter clip matters. Internal frame equality does not guarantee the same captured interval. Require a separate check of wall-clock coverage before and after a real incident, as well as audio, camera-side losses and continuous archive retention. No live cameras or customer media were used.

### Eight feeds on the same laptop

The second comparison used eight software-encoded synthetic fixtures, alternating H.264 and HEVC detection streams with 1080p H.264 main recordings, 15 polls, software decoding and the same two-core quota, Frigate container, detector graph and 3 FPS target. Each configuration ran once. Fixture encoding differed from the original five-camera test.

| OpenVINO | Median detector | Min process FPS | Max skipped FPS | After first three polls, min FPS / max skipped | Peak CPU | Verified clip positions |
|---|---:|---:|---:|---:|---:|---:|
| [CPU](benchmarks/eight-cpu.json) | 47.99 ms | 2.90 | 0 | 2.90 / 0 | 78 °C | 1,515/1,515 |
| [Intel UHD](benchmarks/eight-gpu.json) | 8.40 ms | 2.70 | 0.37 | 3.00 / 0 | 72 °C | 1,620/1,620 |

The Intel detector took 82.5% less time. The first three polls show startup loss, and the CPU run sometimes processed only 2.90 FPS. Both passed the short smoke checks. Neither meets the stricter full-window 3.00 FPS, zero skips and five-minute evidence rule. The 16 manual clips covered 12–14 seconds each and all 3,135 decoded positions matched from their join points. These generated loops cannot establish real event recall, archive coverage or N150 capacity.

### Did one software decoder thread fix startup?

**Keep the default thread policy.** With `FRIGATE_SMOKE_THREADS=1`, all eight active detection inputs reported one thread on the completed run. Other settings followed the eight-camera Intel test, with 45 requested polls instead of 15. The first attempt stopped when the CPU package sensor crossed the 90 °C guard. A cooled retry completed in 420.03 seconds. The full-window target still failed in polls 1 and 2.

| Attempt | Polls | Captured span | Median detector | Minimum processed FPS | Max skipped FPS | Peak CPU |
|---|---:|---:|---:|---:|---:|---:|
| [Stopped](benchmarks/eight-one-thread-stopped.json) · [counters](benchmarks/eight-one-thread-stopped.jsonl) | 33 | 259.35 s | 8.39 ms | 2.70 | 0.30 | 96 °C |
| [Retry](benchmarks/eight-one-thread-retry.json) · [counters](benchmarks/eight-one-thread-retry.jsonl) | 45 | 356.70 s | 8.61 ms | 2.70 | 0.30 | 81 °C |

As a diagnostic, removing the first three polls leaves 332.38 seconds on the retry. All eight feeds then maintained at least 3 FPS with zero sampled skips. Startup remains part of acceptance. Inference time did not improve over the shorter 8.40 ms automatic-thread trial. The unequal durations and thermal interruption prevent a firm comparison of sustained performance. The GPU temperature was unavailable.

The [clip check](benchmarks/eight-one-thread-clips.json) matched 1,665 of 1,665 decoded positions in eight 13–14 second full-resolution exports. These loops yielded only two distinct clip hashes. Clip verification and the startup failure can both be true because main-stream recording and low-stream analysis run separately. Keep recording independent of detector readiness. Test simultaneous starts, staggered reconnects and late joins with labelled incidents during startup before recommending an input-thread override.

## Select a profile

Start with [the hardware probe](hardware-probe.md). Put one profile in the local `.env` file on Linux. Leave the camera list and source roles fixed while changing compute. Keep the same Compose file selection on subsequent starts, stops and replay runs.

| Profile | EDGE_INFERENCE | EDGE_DECODE | COMPOSE_FILE |
|---|---|---|---|
| Existing per-camera presets | GPU | camera | docker-compose.yml |
| Mixed-codec pilot | GPU | software | docker-compose.yml |
| No graphics inside Frigate | CPU | software | docker-compose.yml:compose.cpu.yaml |
| Intel NPU qualification only | NPU | software | docker-compose.yml:compose.intel-npu.yaml |

Run `bash scripts/prepare-config.sh` and `docker compose --profile night-replay config --quiet`. The generated files contain camera URLs and should stay private. The CPU override requires Compose 2.24.4+ with [reset support](https://docs.docker.com/reference/compose-file/merge/#reset-value). The NPU override retains the Intel render device and adds /dev/accel/accel0. Check device permissions and compile the exact network on the target image. N150 has no separate inference NPU. A Coral or Hailo requires different detector configuration and compiled weights. The NPU override is not a generic accelerator switch.

With EDGE_DECODE=camera, qualify individual streams with `hwaccel` set to software, qsv or vaapi. Check the codec of the stream actually used for detection. Earlier [mixed-stream tests](streams.md#five-camera-decoder-trials) saw three VAAPI crashes. A hardware decoder that fails the codec trial should be disabled on the affected stream. Other feeds can keep working settings. The inference selector leaves decoding and the raw high-stream recording role independent.

## Preserve footage even when an alert is missed

- Retain the original encoded main stream at the NVR. Check its clock, archive depth and export path. The browser H.264 view and derived clips can change pixels. Keep originals separately. [Frigate recording behavior](https://docs.frigate.video/configuration/record/) uses camera streams without re-encoding. Packet loss, camera gaps, disk failure and bad timestamps can still remove evidence.
- With **EDGE_CONTINUOUS_DAYS=0** the local Frigate configuration keeps its existing event buffer. This is appropriate only where continuous history is unnecessary or supplied separately. For a standalone recorder, mount a suitably sized disk at `data/frigate` before provisioning, verify the mount on boot and set a positive whole number such as `EDGE_CONTINUOUS_DAYS=14`. Regenerate the configuration. This changes only live Frigate continuous retention. Event settings and external recorders are unchanged. Monitor disk pressure, oldest available time, segment gaps and drive health.
- Use actual high-stream rates from [recording samples](audit-recordings.md). At 2 Mb/s each, five cameras × 14 days × 10.8 GB/day per Mb/s require **1,512 GB** of video. To leave 20% free, allocate at least 1,890 GB usable before extra event exports, audio and other overhead. A 512 GB boot SSD is insufficient. Model VBR peaks, multiple codecs, RAID and separate evidence storage with the [mixed planner](storage-profiles.md).
- Prefer a genuine low stream for detection when people are still large enough in the critical area. Preserve high-stream recording. If the low stream loses a target, move or change the lens, use main-stream detection, or run a second crop on the relevant region. A detector cannot restore details never captured.
- Compare aligned offline clips with [the frame verifier](verify-recording.md). Test export while recording, stream reconnects, power recovery, retention rollover and audio separately. Inspect rejected alerts and full-resolution source segments to find misses.

## Repeat and size the pilot

Use the existing [reproduction instructions](streams.md) for the isolated smoke fixture with its required model, sensor, AC and scratch paths. Use a fresh dedicated directory per trial. Example once those inputs are set:

```sh
export FRIGATE_SMOKE_CAMERAS=5 FRIGATE_SMOKE_CORES=2 FRIGATE_SMOKE_SAMPLES=15
export FRIGATE_SMOKE_DECODE=software
for target in CPU GPU; do
  export FRIGATE_SMOKE_ROOT="$HOME/.cache/cctv-edge/appliance-$target"
  export FRIGATE_SMOKE_DETECTOR="$target"
  bash scripts/frigate-smoke/run.sh smoke || exit 1
  python3 scripts/check_appliance_fixture.py "$FRIGATE_SMOKE_ROOT" --output "$target.json" || exit 1
done
```

Use the [detector budget in the quote form](site-quote.md#use-a-measured-detector-time-in-a-quote) to compare alternatives. For each [site size](site-matrix.csv), separate recorder channel, ingress, egress, disk and power constraints from compute. At 3 FPS per camera, five continuously active feeds with one region per frame request 15 inferences/s. At 32 cameras the same assumption gives 96/s, before multiple regions, decode or tracking. Never use reciprocal median latency as an installed capacity rating. Start with one representative location, then increase simultaneous activity and streams, including an all-motion test. Partition cameras by recorder and risk zone if a unit fails. Keep recordings local if analytics is down. Check [event evaluation and commissioning](acceptance.md) and [multi-camera tracking alternatives](tracking-research.md) before advertising a supported count.
