# Motion gate optimization loop

This local experiment measures a Pillow frame-difference gate and retains every measured candidate, including quality failures. It supplies an executable research loop for CPU preprocessing. The deployed Frigate engine has separate validation and has not been changed by this experiment.

## Reproduce

Use an existing Python environment with Pillow. The measured host had Python 3.14.7, Pillow 12.3.0 and an Apple M5. No package was installed for this run. The standard-library-only site calculator does not require Pillow. These optional motion tests skip when Pillow is absent.

```sh
python3 -m unittest discover -s scripts -p test_motion_loop.py -v
nice -n 15 python3 scripts/motion_loop.py --output docs/motion-results.json --repeats 7
```

[The runner](../scripts/motion_loop.py) records the source SHA256, runtime, UTC, raw wall and calling-thread CPU times, parameters and per-clip quality in [the JSON result](motion-results.json). It uses synchronous Pillow operations, one calling thread, one warmup and seven timed repetitions. Candidate order rotates by repetition to reduce timing-order bias. Mac CPU affinity is not set. Competing host activity can change wall latency, so both CPU and wall time are preserved.

## Fixed workload and quality rules

Each split has eleven 24-frame RGB clips at 640×360. Seeds 42 and 173 generate separate development and held-out positions and event starts. The seven event families cover small objects, low contrast, one-pixel-per-frame movement, a one-frame appearance, the image boundary, an object that stops after appearing, and a tiny faint 2×3 patch. Four nuisance clips cover quiet background, sparse sensor noise, global illumination changes and periodic background movement. Fixture generation is excluded from timing.

Every required event must trigger within two frames of onset, with the one-frame event triggering in that frame. A trigger holds analysis for three frames. The stationary-object clip requires onset detection, with no promise of subsequent tracking. Every negative clip's selected-frame count is reported. A candidate must find all seven events and must not increase the aggregate nuisance selected-frame count over the reference in the same split. The reference itself reacts to illumination and background movement, so this guard permits those existing false triggers.

The reference converts both the current and previous RGB frames to luma at each step. The cached variant reuses the preceding luma image. Resize candidates cache the preceding processed image and resize the new luma image using BOX. The timed region includes conversion, resize, difference, histogram, decision, state and hold bookkeeping. Resized thresholds and minimum changed pixels are explicit in the artifact.

Selection uses the lowest development median CPU time among passing candidates. The selected candidate must then pass the held-out quality rules and exceed a 1.05× held-out CPU speedup. Otherwise the loop retains the reference. All held-out candidate scores remain visible for review, with no further parameter tuning in this run.

## Measured results

For 264 frames in the held-out split, the following medians include all gate processing.

| Candidate | CPU ms | Wall ms | CPU speedup | Quality | Missed events |
| --- | ---: | ---: | ---: | --- | --- |
| reference-repeat-conversion | 222.53 | 400.37 | 1.00× | Pass | None |
| cache-previous-luma | 199.45 | 247.62 | 1.12× | Pass | None |
| resize-320 | 199.66 | 241.31 | 1.11× | Fail | tiny-faint/tiny-faint |
| resize-160 | 108.77 | 151.86 | 2.05× | Fail | tiny-faint/tiny-faint |
| resize-80 | 76.28 | 132.69 | 2.92× | Fail | small/small, low-contrast/low-contrast, tiny-faint/tiny-faint |
| resize-160-sensitive | 109.77 | 185.81 | 2.03× | Pass | None |

Selected **resize-160-sensitive**. It found all seven held-out events and selected 46/96 nuisance frames. The overall analysis duty fraction was 41.3%. The cached full-resolution variant preserves the reference's decisions exactly. The lower-resolution passing configuration preserves the declared event and nuisance guards, with different individual decisions.

Seven tests verify event bounds and successful reference detection, exact cached-luma decisions, rejection of an all-negative gate, missed tiny motion under aggressive resize, deterministic seeds, the three-frame hold, and rejection of increased nuisance duty.

## Deployment boundary and next experiment

The baseline is a simple Python/Pillow reference. The reported speedup applies to this measured preprocessing workload on this host. Compressed-video decoding, network input, semantic detection, tracking, clip recording, GPU behavior and Frigate overhead are excluded. Short synthetic timings cannot establish sustained capacity for any camera count or an Intel mini PC.

Before selecting a production motion policy, evaluate representative consented clips with night IR transitions, rain, insects, headlights, camera shake, compression, occlusion and crowds. Fix acceptance rules before tuning and preserve the original clips and event labels. Record full pipeline CPU, dropped frames, detector recall, complete event clips and sustained thermal behavior. The faint patch and one-frame fixtures should remain regression cases while that evaluation grows.
