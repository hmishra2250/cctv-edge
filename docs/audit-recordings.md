# Measure recording storage from completed local clips

`audit_recordings.py` estimates storage from explicitly selected offline recordings. It reads each file's size and asks FFprobe for its container duration. It prints JSON with numbered samples and aggregate measurements. It omits paths, filenames, camera identities, recording timestamps, tags and FFprobe diagnostics.

Run from the repository root with Python 3.10 or newer and FFprobe on `PATH`.

```sh
python3 scripts/audit_recordings.py \
  /path/to/completed-day-clip.mp4 /path/to/completed-night-clip.mp4 \
  --cameras 4 --hours-per-day 24
```

Choose completed clips from one camera profile with the same recording settings. Run separate audits for groups with different settings. Include representative daylight, infrared, crowded, quiet and weather conditions in proportions appropriate to the site. The camera count is a supplied extrapolation. The tool does not discover cameras or infer how many distinct streams the files represent.

The tool accepts explicit regular media files with MP4/M4V/MOV, MKV/WebM, AVI, MPEG-TS/MTS/M2TS or MPEG/MPG extensions. It rejects directories, playlists, URLs, empty files and repeated references to the same filesystem inode. It never walks directories. FFprobe receives a local-file protocol whitelist and a media-format whitelist, so it cannot open network protocols or playlist demuxers. Each probe has a twenty-second timeout. Failures report only a sample number and a generic cause. A changing file is rejected to avoid auditing a recording still being written.

## How the numbers are calculated

The duration-weighted container rate in Mbps is `8 × total_file_bytes ÷ total_duration_seconds ÷ 1,000,000`. Summing file sizes and durations handles unequal clip lengths. Averaging individual clip rates without their durations would give a different and potentially misleading result.

For example, a one-second 125,000-byte clip has a 1 Mbps rate and a three-second 750,000-byte clip has a 2 Mbps rate. Their combined rate is 1.75 Mbps. Extrapolating that rate continuously produces 18.9 decimal GB per camera per 24 hours. Four such channels recording twelve hours daily project to 37.8 decimal GB per day.

`min_segment_container_mbps` and `max_segment_container_mbps` describe average rates across the selected whole files. They do not measure frame-level or network bursts. Sample durations can overlap in time, so `total_sample_seconds` reports summed media duration and does not establish wall-clock coverage or gaps. Audio, container metadata and muxing overhead are included in the file bytes. The rate is unsuitable as a video-only field unless those components are accounted for separately.

The following output fields are useful for quotation work.

| Field | Interpretation |
| --- | --- |
| `duration_weighted_container_mbps` | Average total encoded file rate across all selected media duration. |
| `per_camera_continuous_24h_gb` | Expected daily decimal GB for one stream if the measured rate persists all day. |
| `extrapolated_scheduled_site_gb_per_day` | The daily estimate multiplied by supplied camera count and recording hours divided by 24. |
| `min_segment_container_mbps`, `max_segment_container_mbps` | Lowest and highest selected whole-file average rates. |
| `samples` | Sample number, bytes, media duration and container rate, without file identity. |

Use the measured total file rate as a first approximation for the combined recording rate in [the mixed storage calculator](storage-profiles.md). If putting this rate in `video_mbps`, set `audio_kbps=0` because recorded audio is already included. Its default 5% overhead allowance then becomes an additional allowance above the measured container bytes. Adjust that allowance explicitly when appropriate. Measure peak video separately before filling `peak_video_mbps`; a maximum whole-file average cannot certify a peak limit.

The audit does not infer event fractions from a collection of event clips, since the time spent without events is absent. Measure the union of event windows against a known eligible observation period before selecting event fractions. It also does not predict detector throughput, choose codecs, check image quality, apply retention policies, or account for free-space reserve, parity, snapshots, exports, filesystem block allocation and host logs.

Synthetic fixtures can verify execution and arithmetic, but their rates cannot size an actual customer's storage. A real storage estimate needs representative completed footage and the site's retention requirements. No stream URLs, credentials or personal recording filenames are needed in a committed report.

## Verification

```sh
python3 -m unittest discover -s scripts -p 'test_audit_recordings.py' -v
```

The eight tests mock FFprobe and check duration weighting, daily extrapolation, output privacy, offline process arguments, duplicate and unsupported inputs, invalid durations, suppressed diagnostics, changing files and CLI JSON. A real FFprobe smoke run on a synthetic fixture remains a separate execution check.

## Ubunex smoke check

On 20 December 2026 the two [video proxy fixtures](video-smoke.md) were measured separately with local FFprobe.

| Synthetic clip | Duration | Container bytes | Container Mbps | Projected GB per 24 hours |
| --- | ---: | ---: | ---: | ---: |
| [Main](benchmarks/storage-high.json) | 6 s | 3,138,890 | 4.1852 | 45.20 |
| [Substream](benchmarks/storage-low.json) | 6 s | 426,673 | 0.5689 | 6.14 |

These are projections from two different synthetic profiles. Recording only the substream would lose detail. Retaining the main stream and using the substream solely for detection adds decode/network work but no second archive. For [mixed storage planning](storage-profiles.md) use the measured container Mbps with audio set to zero when the measured files already include all audio. Add any further storage overhead only once. Use a separate network measurement for burst throughput.
