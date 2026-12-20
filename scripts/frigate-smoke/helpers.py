#!/usr/bin/env python3
"""Offline configuration and evidence helpers for the bounded smoke harness."""
import copy
import datetime as dt
import json
import math
import os
import re
import shutil
from pathlib import Path
import sys

FIELDS = ('camera_fps', 'process_fps', 'skipped_fps', 'detection_fps')


def options(environment):
    count = int(environment.get('FRIGATE_SMOKE_CAMERAS', '2'))
    cores = float(environment.get('FRIGATE_SMOKE_CORES', '0.5'))
    samples = int(environment.get('FRIGATE_SMOKE_SAMPLES', '3'))
    if not 1 <= count <= 128 or cores not in (0.5, 1, 2) or not 3 <= samples <= 45:
        raise ValueError('Use 1 to 128 cameras, 0.5/1/2 CPU cores, and 3 to 45 samples')
    return count, cores, samples


def camera_specs(count):
    if type(count) is not int or not 1 <= count <= 128:
        raise ValueError('Use 1 to 128 cameras')
    if count == 2:
        return [
            {'id': 'synthetic', 'codec': 'h264', 'detect': 'synthetic-motion-h264.mp4',
             'record': 'synthetic-high.mp4'},
            {'id': 'synthetic_hevc', 'codec': 'hevc', 'detect': 'synthetic-motion-hevc.mp4',
             'record': 'synthetic-motion-hevc.mp4'},
        ]
    names = ['synthetic', 'synthetic_hevc'][:count] + [f'synthetic_{i}' for i in range(3, count + 1)]
    return [dict(id=name, codec='h264' if index % 2 == 0 else 'hevc',
                 detect=f'streams/{name}/detect.mp4', record=f'streams/{name}/main.mp4')
            for index, name in enumerate(names)]


def decoder(environment):
    value = environment.get('FRIGATE_SMOKE_DECODE', 'vaapi')
    if value not in ('vaapi', 'software'):
        raise ValueError('Use vaapi or software decoding')
    return value


def decoder_errors(log, names):
    # Report counts only. Docker logs may contain credentials on startup.
    crashes = dict.fromkeys(names, 0)
    for camera in re.findall(r'ffmpeg process crashed unexpectedly for ([a-z0-9_]+)', log, re.I):
        if camera in crashes:
            crashes[camera] += 1
    return {
        'crashes_by_camera': crashes,
        'crashes': log.lower().count('ffmpeg process crashed unexpectedly'),
        'surface_sync_errors': log.lower().count('failed to sync surface'),
        'read_errors': log.lower().count('unable to read frames from ffmpeg'),
    }


def decoder_ok(errors):
    return not any(errors[field] for field in ('crashes', 'surface_sync_errors', 'read_errors'))


def detector(environment):
    device = environment.get('FRIGATE_SMOKE_DETECTOR', 'GPU')
    if device not in ('CPU', 'GPU'):
        raise ValueError('Use CPU or GPU for OpenVINO inference')
    return device


def decode_threads(environment):
    value = environment.get('FRIGATE_SMOKE_THREADS', 'auto')
    if value not in ('auto', '1', '2') or (value != 'auto' and decoder(environment) != 'software'):
        raise ValueError('Use auto, or 1 or 2 threads with software decoding')
    return value


def configuration(template, count, mode='vaapi', device='GPU', threads='auto'):
    decoder({'FRIGATE_SMOKE_DECODE': mode})
    decode_threads({'FRIGATE_SMOKE_THREADS': threads, 'FRIGATE_SMOKE_DECODE': mode})
    camera_specs(count)
    result = copy.deepcopy(template)
    result['detectors']['ov']['device'] = detector({'FRIGATE_SMOKE_DETECTOR': device})
    if mode == 'software':
        result['ffmpeg']['hwaccel_args'] = []
        for camera in result['cameras'].values():
            camera['ffmpeg']['hwaccel_args'] = []
    def apply_threads():
        if threads != 'auto':
            for camera in result['cameras'].values():
                for entry in camera['ffmpeg']['inputs']:
                    if 'detect' in entry['roles']:
                        entry['input_args'] += ' -threads ' + threads
        return result
    if count == 2:
        return apply_threads()
    cameras = {}
    for spec in camera_specs(count):
        cameras[spec['id']] = {'ffmpeg': {'hwaccel_args': 'preset-vaapi' if mode == 'vaapi' else [], 'inputs': [
            {'path': '/synthetic/' + spec['detect'], 'input_args': '-stream_loop -1 -re',
             'roles': ['detect']},
            {'path': '/synthetic/' + spec['record'], 'input_args': '-stream_loop -1 -re',
             'roles': ['record']},
        ]}}
    result['cameras'] = cameras
    return apply_threads()


def archive_check(camera_id, count, event, info, metadata):
    # The original two-camera HEVC fixture records the substream directly.
    expected = ('hevc', 640, 360) if count == 2 and camera_id == 'synthetic_hevc' else ('h264', 1920, 1080)
    stream = next(iter(metadata.get('streams', [])), {})
    actual = tuple(stream.get(field) for field in ('codec_name', 'width', 'height'))
    size = info.get('bytes', 0)
    frames = str(stream.get('nb_read_frames', ''))
    decoded = int(frames) if frames.isascii() and frames.isdigit() else 0
    ok = (event.get('camera') == camera_id and info.get('status') == 200
          and valid_number(size) and size > 0 and decoded > 0 and actual == expected)
    return {'ok': ok, 'bytes': size, 'decoded_frames': decoded, 'codec': actual[0], 'width': actual[1], 'height': actual[2]}


def motion_command(destination, codec, index):
    if codec not in ('h264', 'hevc') or not 0 <= index < 128:
        raise ValueError('Use an H264/HEVC fixture index from 0 to 127')
    # Each camera has its own encoder/source and a different small-box trajectory.
    overlay = (f"[0:v][1:v]overlay=x='{20 + index % 5 * 10}+mod(t*{30 + index * 5},500)'"
               f":y={40 + index % 5 * 50}:enable='gte(t,5)',format=nv12,hwupload")
    return ['ffmpeg', '-v', 'error', '-y', '-threads', '1', '-filter_complex_threads', '1',
            '-vaapi_device', '/dev/dri/renderD128', '-f', 'lavfi', '-i',
            'color=c=black:s=640x360:r=15:d=20', '-f', 'lavfi', '-i',
            'color=c=white:s=32x32:r=15:d=20', '-filter_complex', overlay,
            '-c:v', codec + '_vaapi', '-b:v', '300k', '-t', '20', '-an', str(destination)]


def timeout_seconds(count, samples):
    # Preserve the existing 240-second budget through ten polls. Extra cameras
    # have independent fixture encoding; polling remains bounded to 45 samples.
    camera_specs(count)
    if not 3 <= samples <= 45:
        raise ValueError('Use 3 to 45 samples')
    return 240 + 8 * max(0, samples - 10) + 60 * max(0, count - 2)


def encoder(environment):
    value = environment.get('FRIGATE_SMOKE_ENCODER', 'vaapi')
    if value not in ('vaapi', 'software'):
        raise ValueError('Use vaapi or software fixture encoding')
    return value


def needs_intel(environment, phase='smoke'):
    options(environment)
    encoding, decoding, device = encoder(environment), decoder(environment), detector(environment)
    return phase == 'openvino' or encoding == 'vaapi' or decoding == 'vaapi' or device == 'GPU'


def fixture_command(command, codec, encoding):
    """Convert this harness's VAAPI fixture command for a software-only host."""
    encoder({'FRIGATE_SMOKE_ENCODER': encoding})
    if encoding == 'vaapi':
        return list(command)
    if codec not in ('h264', 'hevc'):
        raise ValueError('Use H264 or HEVC encoding')
    result = []
    index = 0
    while index < len(command):
        flag = command[index]
        if flag in ('-vaapi_device', '-init_hw_device', '-filter_hw_device'):
            index += 2
            continue
        if flag == '-c:v':
            result.extend(['-c:v', 'libx264' if codec == 'h264' else 'libx265',
                           '-preset', 'ultrafast', '-threads', '1'])
            if codec == 'hevc':
                result.extend(['-x265-params', 'pools=none:frame-threads=1'])
            index += 2
            continue
        result.append('-crf' if flag == '-qp' else
                      flag.replace(',hwupload', '').replace('format=nv12', 'format=yuv420p'))
        index += 1
    return result


def required_space_bytes(count, samples, encoding='vaapi'):
    # Conservative synthetic workload allowance, not a customer retention quote.
    budget = timeout_seconds(count, samples) + (120 if encoding == 'software' else 0)
    return 2 * 1024**3 + count * (budget + 30) * 1_000_000  # 8 Mbit/s per camera


def check_space(root, count, samples, encoding):
    needed = required_space_bytes(count, samples, encoding)
    free = shutil.disk_usage(root).free
    if free < needed:
        raise ValueError(f'Scratch needs {needed / 1024**3:.1f} GiB free; available {free / 1024**3:.1f} GiB')
    return needed


def valid_number(value):
    return type(value) in (int, float) and 0 <= value < 1e12 and math.isfinite(value)


def snapshot(stats, names, captured_at=None):
    if not isinstance(stats, dict) or not isinstance(stats.get('cameras'), dict):
        raise ValueError('Missing camera stats')
    def counters(row, fields):
        return ({key: row[key] for key in fields if valid_number(row.get(key))}
                if isinstance(row, dict) else {})
    detectors = stats.get('detectors', {})
    return {
        'captured_at': captured_at or dt.datetime.now(dt.timezone.utc).isoformat(),
        'stats': {
            'cameras': {name: counters(stats['cameras'][name], FIELDS)
                        for name in names if name in stats['cameras']},
            'detectors': {str(index): counters(row, ('inference_speed',))
                          for index, row in enumerate(detectors.values())}
                         if isinstance(detectors, dict) else {},
        },
    }


def steady_checks(samples, names):
    final = samples[-3:]
    checks = {}
    for name in names:
        frames = [sample.get('camera', {}) if name == 'synthetic'
                  else sample.get('other_cameras', {}).get(name, {}) for sample in final]
        healthy = len(final) == 3 and all(
            all(valid_number(frame.get(field)) for field in FIELDS)
            and frame['camera_fps'] >= 2.8 and frame['process_fps'] >= 2.8 and frame['skipped_fps'] == 0
            for frame in frames)
        active = any(valid_number(frame.get('detection_fps')) and frame['detection_fps'] > 0
                     and any(isinstance(detector, dict)
                             and valid_number(detector.get('inference_speed'))
                             and detector['inference_speed'] > 0
                             for detector in sample.get('detectors', {}).values())
                     for frame, sample in zip(frames, final))
        checks[name + '_steady'] = healthy and active
    return checks


def main():
    count, _, samples = options(os.environ)
    if len(sys.argv) == 3 and sys.argv[1] == 'needs-intel':
        print('yes' if needs_intel(os.environ, sys.argv[2]) else 'no')
        return
    if len(sys.argv) == 3 and sys.argv[1] == 'space':
        print(check_space(sys.argv[2], count, samples, encoder(os.environ)))
        return
    if sys.argv[1:] == ['timeout']:
        print(timeout_seconds(count, samples) + (120 if encoder(os.environ) == 'software' else 0))
        return
    if len(sys.argv) != 3 or sys.argv[1] != 'prepare':
        raise SystemExit('Use helpers.py prepare SCRATCH or helpers.py timeout')
    destination = Path(sys.argv[2]) / 'smoke/config/config.yml'
    template = json.loads(Path(__file__).with_name('config.json').read_text())
    destination.write_text(json.dumps(configuration(template, count, decoder(os.environ), detector(os.environ), decode_threads(os.environ)), indent=2) + '\n')


if __name__ == '__main__':
    main()
