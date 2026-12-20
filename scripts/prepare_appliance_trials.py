#!/usr/bin/env python3
"""Prepare three private replay pairs on the Linux appliance. Never start or alter Frigate."""
import argparse
import json
from pathlib import Path
import platform
import re

from check_frigate_capture import number
from hardware_probe import collect, plans


def prepare(root, machine, accelerator, cameras, fps):
    if not machine.strip() or accelerator not in ('CPU', 'GPU', 'NPU') or not number(fps) or fps <= 0:
        raise ValueError('Supply a machine description, candidate accelerator and positive detection FPS')
    if (not cameras or len(set(cameras)) != len(cameras)
            or any(not re.fullmatch(r'[A-Za-z0-9_-]+', name) for name in cameras)):
        raise ValueError('Use unique camera IDs with letters, digits, underscores or hyphens')
    hardware = collect()
    if platform.system() != 'Linux' or not hardware['cpu_model'] or not hardware['memory_kib']:
        raise ValueError('Run on the target Linux host with CPU and RAM inventory available')
    inventory = dict(schema_version=1, platform='Linux', hardware=hardware, trials=plans(hardware),
                     scope='Passive inventory. Confirm runtime device selection during replay.')
    spec = dict(schema_version=1, machine=machine, accelerator=accelerator,
                cameras=dict.fromkeys(cameras, fps), hardware='../hardware.json',
                max_cpu_c=85, max_gpu_c=80, temperatures='temperatures.jsonl', labels='../labels.json',
                recordings={name: dict(source=f'../{name}-source.mp4', recording=f'{name}-recording.mp4')
                            for name in cameras})
    for mode in ('baseline', 'candidate'):
        spec[mode] = dict(config=f'../{mode}.yml', stats=f'{mode}.jsonl', events=f'{mode}-events.json')

    # Shared inputs stay fixed. Each pair must supply independent captures and exports.
    root.mkdir(mode=0o700)
    (root/'hardware.json').write_text(json.dumps(inventory, indent=2)+'\n')
    for index in range(1, 4):
        folder = root/f'trial-{index}'
        folder.mkdir(mode=0o700)
        (folder/'trial.json').write_text(json.dumps(spec, indent=2)+'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('trial'))
    parser.add_argument('--machine', required=True)
    parser.add_argument('--accelerator', required=True, choices=['CPU', 'GPU', 'NPU'])
    parser.add_argument('--fps', type=float, required=True, help='Detection target for each camera')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--cameras', nargs='+', help='Actual Frigate camera IDs')
    group.add_argument('--count', type=int, help='Generate cam_1 through cam_N for a planned replay')
    args = parser.parse_args()
    if args.count is not None and not 1 <= args.count <= 4096:
        parser.error('Generate 1 to 4096 IDs or supply the actual camera list')
    cameras = args.cameras or [f'cam_{i+1}' for i in range(args.count)]
    try:
        prepare(args.out, args.machine, args.accelerator, cameras, args.fps)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f'Created {args.out}/hardware.json and three trial manifests for {len(cameras)} cameras.')
    print('Replay evidence is still required. See docs/field-qualification.md.')


if __name__ == '__main__':
    main()
