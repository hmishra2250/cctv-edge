#!/usr/bin/env python3
"""Measure a Pillow frame-difference gate on fixed synthetic RGB clips."""
import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import statistics
import time
from PIL import Image, ImageChops, ImageDraw, __version__ as pillow_version

SIZE = (640, 360)
FRAMES = 24
HOLD = 3
THRESHOLD = 5
MIN_PIXELS = 6


@dataclass
class Clip:
    name: str
    frames: list
    events: tuple  # (event identifier, start frame, last permitted trigger)


@dataclass(frozen=True)
class Candidate:
    name: str
    width: int = 640
    cached: bool = True
    threshold: int = THRESHOLD
    min_pixels: int = MIN_PIXELS


CANDIDATES = (
    Candidate('reference-repeat-conversion', cached=False),
    Candidate('cache-previous-luma'),
    Candidate('resize-320', 320, True, 5, 2),
    Candidate('resize-160', 160, True, 5, 1),
    Candidate('resize-80', 80, True, 5, 1),
    Candidate('resize-160-sensitive', 160, True, 1, 1),
)


def fixtures(seed):
    """Seed changes positions and start frames, never quality requirements."""
    rng = random.Random(seed)
    base = Image.new('RGB', SIZE, (90, 90, 90))
    # A fixed texture makes interpolation work and preserves low contrast tests.
    draw = ImageDraw.Draw(base)
    for _ in range(200):
        x, y = rng.randrange(640), rng.randrange(360)
        draw.point((x, y), fill=(92, 89, 91))
    clips = []
    specs = [('small', 3, 3, 30, 2, 8), ('low-contrast', 8, 8, 6, 2, 8),
             ('slow', 9, 11, 16, 1, 10), ('brief', 5, 7, 20, 3, 1),
             ('boundary', 5, 9, 20, 1, 7), ('stationary-after-entry', 7, 11, 20, 0, 10),
             ('tiny-faint', 2, 3, 6, 1, 5)]
    for name, w, h, contrast, velocity, duration in specs:
        start = rng.randrange(5, 9)
        x = 0 if name == 'boundary' else rng.randrange(13, 550)
        y = rng.randrange(13, 320)
        frames = []
        for i in range(FRAMES):
            if start <= i < start + duration:
                frame = base.copy()
                shift = (i - start) * velocity
                ImageDraw.Draw(frame).rectangle((x + shift, y, x + shift + w - 1, y + h - 1), fill=(90+contrast,)*3)
                frames.append(frame)
            else:
                frames.append(base)
        clips.append(Clip(name, frames, ((name, start, min(start+2, start+duration-1)),)))
    clips.append(Clip('quiet', [base]*FRAMES, ()))
    noisy = []
    for _ in range(FRAMES):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        for _ in range(150):
            draw.point((rng.randrange(640), rng.randrange(360)), fill=(rng.randrange(88, 93),)*3)
        noisy.append(frame)
    clips.append(Clip('sensor-noise', noisy, ()))
    # These nuisance clips intentionally expose the simple gate's false triggers.
    clips.append(Clip('illumination', [Image.new('RGB', SIZE, (90+(12 if i%4==0 else 0),)*3) for i in range(FRAMES)], ()))
    background = []
    for i in range(FRAMES):
        frame = base.copy()
        ImageDraw.Draw(frame).rectangle((600+i%2, 330, 610+i%2, 340), fill=(110,)*3)
        background.append(frame)
    clips.append(Clip('background-motion', background, ()))
    return clips


def prepare(frame, candidate):
    luma = frame.convert('L')
    if candidate.width != SIZE[0]:
        luma = luma.resize((candidate.width, SIZE[1]*candidate.width//SIZE[0]), Image.Resampling.BOX)
    return luma


def decisions(clip, candidate):
    previous = prepare(clip.frames[0], candidate) if candidate.cached else clip.frames[0]
    triggers, selected = [False], [False]
    hold_until = -1
    for i, frame in enumerate(clip.frames[1:], 1):
        current = prepare(frame, candidate)
        old = previous if candidate.cached else prepare(previous, candidate)
        histogram = ImageChops.difference(current, old).histogram()
        trigger = sum(histogram[candidate.threshold:]) >= candidate.min_pixels
        if trigger:
            hold_until = i + HOLD - 1
        triggers.append(trigger)
        selected.append(i <= hold_until)
        previous = current if candidate.cached else frame
    return triggers, selected


def quality(clips, outputs, reference=None):
    rows = []
    missed = []
    for clip, (triggers, selected) in zip(clips, outputs):
        events = []
        for name, start, last in clip.events:
            delay = next((i-start for i in range(start, last+1) if triggers[i]), None)
            if delay is None:
                missed.append(clip.name + '/' + name)
            events.append({'id': name, 'start_frame': start, 'last_trigger_frame': last, 'delay_frames': delay})
        rows.append({'clip': clip.name, 'events': events, 'triggers': sum(triggers),
                     'selected_frames': sum(selected), 'frames': len(selected),
                     'negative_selected_frames': sum(selected) if not clip.events else 0})
    negative_selected = sum(r['negative_selected_frames'] for r in rows)
    negative_frames = sum(r['frames'] for r, c in zip(rows, clips) if not c.events)
    negative_limit = reference['negative_selected_frames'] if reference else negative_selected
    return {'passed': not missed and negative_selected <= negative_limit,
            'missed_events': missed, 'events': sum(len(c.events) for c in clips),
            'negative_selected_frames': negative_selected, 'negative_frames': negative_frames,
            'negative_selected_fraction': negative_selected/negative_frames,
            'analysis_duty_fraction': sum(r['selected_frames'] for r in rows)/sum(r['frames'] for r in rows),
            'clips': rows}


def execute(clips, candidate):
    return [decisions(clip, candidate) for clip in clips]


def benchmark_all(clips, repeats):
    # Interleave a predetermined rotated order to reduce order/scheduling bias.
    for candidate in CANDIDATES:
        execute(clips, candidate)
    measured = {c.name: {'wall': [], 'cpu': [], 'outputs': None} for c in CANDIDATES}
    for repeat in range(repeats):
        offset = repeat % len(CANDIDATES)
        order = CANDIDATES[offset:] + CANDIDATES[:offset]
        for candidate in order:
            cpu_start = time.thread_time_ns()
            wall_start = time.perf_counter_ns()
            outputs = execute(clips, candidate)
            wall_ms = (time.perf_counter_ns()-wall_start)/1e6
            cpu_ms = (time.thread_time_ns()-cpu_start)/1e6
            row = measured[candidate.name]
            row['wall'].append(wall_ms)
            row['cpu'].append(cpu_ms)
            row['outputs'] = outputs
    return measured


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('docs/motion-results.json'))
    parser.add_argument('--repeats', type=int, default=5)
    args = parser.parse_args()
    if not 5 <= args.repeats <= 20:
        parser.error('repeats must be from 5 through 20')
    splits = {'development': fixtures(42), 'held_out': fixtures(173)}
    rows = []
    baselines = {}
    development = []
    # Fix the winner using development only before opening held-out scores.
    for split, clips in splits.items():
        baseline_quality = None
        measurements = benchmark_all(clips, args.repeats)
        for candidate in CANDIDATES:
            measured = measurements[candidate.name]
            outputs, milliseconds, cpu_ms = measured['outputs'], measured['wall'], measured['cpu']
            metrics = quality(clips, outputs, baseline_quality)
            if baseline_quality is None:
                baseline_quality = metrics
                baselines[split] = (outputs, statistics.median(milliseconds), statistics.median(cpu_ms))
            identical = outputs == baselines[split][0]
            row = {'split': split, 'candidate': candidate.__dict__, 'milliseconds': milliseconds,
                   'median_ms': statistics.median(milliseconds), 'cpu_milliseconds': cpu_ms,
                   'median_cpu_ms': statistics.median(cpu_ms), 'quality': metrics,
                   'exact_reference_decisions': identical,
                   'reference_speedup': baselines[split][1]/statistics.median(milliseconds),
                   'reference_cpu_speedup': baselines[split][2]/statistics.median(cpu_ms)}
            rows.append(row)
            if split == 'development' and metrics['passed']:
                development.append(row)
        if split == 'development':
            selected = min(development, key=lambda r:r['median_cpu_ms'])['candidate']['name']
    held = next(r for r in rows if r['split']=='held_out' and r['candidate']['name']==selected)
    if not held['quality']['passed'] or held['reference_cpu_speedup'] <= 1.05:
        selected = CANDIDATES[0].name
    result = {'schema_version': 1, 'utc': datetime.now(timezone.utc).isoformat(),
              'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'environment': {'python': platform.python_version(), 'pillow': pillow_version,
                              'platform': platform.platform(), 'machine': platform.machine(),
                              'processor': platform.processor(), 'logical_cpus': os.cpu_count(),
                              'threads': 'Pillow operations used here run synchronously on the calling thread'},
              'input': {'size': SIZE, 'mode': 'RGB', 'frames_per_clip': FRAMES, 'clips_per_split': 11,
                        'development_seed': 42, 'held_out_seed': 173, 'hold_frames': HOLD,
                        'event_trigger_deadline_frames': 2},
              'repeats': args.repeats, 'warmups': 1, 'timing_order': 'rotate candidate order by repeat index',
              'selection': 'minimum development median CPU time among quality-passing settings, require held-out quality and CPU speedup >1.05',
              'selected': selected, 'results': rows,
              'limitations': ['Synthetic fixtures only, no real camera/detector/codec/GPU timing.',
                              'Reference is a simple repeated-conversion Pillow gate, not the deployed Frigate engine.',
                              'Generation excluded. RGB-to-luma, resizing, differences, histogram, state and hold decisions included.',
                              'Illumination and background movement produce false triggers in the reference.',
                              'A passing gate does not establish downstream semantic recall or camera capacity.']}
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'output': str(args.output), 'selected': selected, 'held_out': [
        {'name':r['candidate']['name'], 'median_ms':round(r['median_ms'],3),
         'speedup':round(r['reference_speedup'],3),
         'cpu_speedup':round(r['reference_cpu_speedup'],3), 'passed':r['quality']['passed'],
         'missed':r['quality']['missed_events']} for r in rows if r['split']=='held_out']}, indent=2))


if __name__ == '__main__':
    main()
