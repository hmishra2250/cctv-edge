# Verify an original video against its recording

Use this offline check when a proposed recording or restream change claims to preserve the picture. It compares every decoded frame in two explicitly selected, completed local clips. Their intended start and end must cover the same scene interval. The files can use different containers or different absolute timestamp origins.

From the repository root, with Python 3.10+, FFmpeg and FFprobe available on PATH, run the following command. No Python packages are required.

```sh
python3 scripts/verify_recording.py original.mp4 recorded.mkv
```

Exit 0 means both clips were fully decoded within the configured limit, every frame had the same decoded bytes in the same order, dimensions matched, presentation timestamps agreed relative to each clip's first frame, every frame's duration agreed and timestamps increased. Default timing tolerance is two milliseconds to accommodate container time-base rounding. Exit 1 means a comparison failed or was incomplete. Exit 2 means invalid inputs or decoding failed. A failed comparison still prints useful JSON. The report omits local paths, footage and raw digests.

The default limit is 1,800 frames per clip, about one minute at 30 FPS. The scanner asks for one extra frame to detect truncation. An incomplete scan always fails. Use small representative clips or raise `--max-frames` to at most 3,600. Each decode has a 120-second timeout, one decoder thread and one output thread. Frame comparisons run on CPU. No camera connection, GPU or recording setting is changed.

```sh
python3 scripts/verify_recording.py original.mp4 recorded.mkv --max-frames 3600 --timing-tolerance .002
```

The report includes source and recorded frame counts, matched and unmatched frames, differing ranges with zero-based indices, the constant timestamp shift and the maximum relative timing and duration errors. Long intervals exceeding 1.5 times each clip's median positive interval are listed for review. Variable-frame-rate content can legitimately contain such intervals. If both clips contain the same original gap, equality can pass while the source gap remains visible in the report. Inspect camera timing separately.

Decoded SHA256 hashes test pixel preservation. They do not establish an identical encoded bitstream or container. They also do not measure audio, color metadata, orientation metadata, recording segments outside the selected samples, frames lost before the original sample, object recognition or incident recall. A decoder may apply codec cropping before hashing. Static scenes can contain repeated identical frames, which makes the location of a missing repeated frame ambiguous. Counts and timing still detect a length change. Different lossy encodes usually fail pixel equality without proving that their visible quality is unacceptable.

Keep main-stream recording independent of analytics. Validate recording coverage with [archive checks](audit-recordings.md) and compare labelled events with [the incident acceptance procedure](acceptance.md#measuring-event-quality). A model that fails to detect a person can coexist with a perfectly preserved recording.

## Reproducible media checks

The test suite generates a two-second, 64×48, 10 FPS changing scene in a temporary directory and stores it with the lossless FFV1 codec. It then verifies the following cases using the real local FFmpeg executable.

| Fixture | Expected result |
| --- | --- |
| Packet-copy MKV into AVI | Pass with 20 identical frames |
| Packet-copy with a three-second timestamp shift | Pass with the reported constant shift |
| Remove frame 8 and retain original presentation timing | Fail with one missing source frame and a long interval |
| Negate the image and encode losslessly | Fail pixel comparison |
| Scan only the first five frames | Fail as incomplete |

```sh
python3 -m unittest discover -s scripts -p test_verify_recording.py -v
```

Pure Python tests additionally cover duplicated or reordered frames, changed dimensions, nonincreasing timestamps, altered frame duration and frozen scenes. FFmpeg integration cases skip when either binary is unavailable. The fixtures contain no camera data and clean themselves up after the tests.
