#!/usr/bin/env python3
"""Four simultaneous MP4 consumers of a synthetic H.264 fixture on Linux."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import secrets
import signal
import subprocess
import tempfile
import time
from test_video_smoke import free_port, run, wait_ready

IMAGE = 'alexxit/go2rtc:1.9.9'
MODES = ('encode', 'direct', 'direct', 'encode')


def source(stream, mode):
    if mode == 'direct':
        return f'rtsp://127.0.0.1:8554/{stream}?video=h264#media=video'
    if mode == 'encode':
        return f'ffmpeg:{stream}#video=h264'
    raise ValueError('Unknown transport')


def capture(item):
    url, file = item
    p = subprocess.run(['curl','--silent','--show-error','--max-time','14','--noproxy','*',
                        '--output',str(file),'--write-out','%{http_code} %{time_starttransfer}',url],
                       stdout=subprocess.PIPE, text=True, timeout=16)
    code, first = p.stdout.split()
    if p.returncode != 0 or code != '200':
        raise RuntimeError(f'Capture failed, HTTP {code}, curl {p.returncode}, {file.read_bytes()[:240] if file.exists() else None!r}')
    return dict(first_byte_s=float(first), bytes=file.stat().st_size)


def cpu_time(counter):
    return int(dict(line.split() for line in counter.read_text().splitlines())['usage_usec'])/1e6


def decoded_hashes(path):
    out = run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads', '1', '-i', str(path),
               '-an', '-pix_fmt', 'yuv420p', '-threads', '1', '-fps_mode', 'passthrough',
               '-f', 'framehash', '-hash', 'sha256', '-'], timeout=12).stdout
    return [line.split(',')[-1].strip() for line in out.splitlines() if line and not line.startswith('#')]


def sequence_match(hashes, originals):
    # Live joins can begin on any keyframe. Permit one initial offset, never
    # resynchronize inside a recording to conceal a lost or duplicated frame.
    return max((sum(h == originals[(i + offset) % len(originals)] for i, h in enumerate(hashes)), offset)
               for offset in range(len(originals)))


def measure(fixture, mode):
    name = 'edge-synthetic-browser-'+secrets.token_hex(6)
    port = free_port()
    origin = f'http://127.0.0.1:{port}'
    streams = {}
    for i in range(4):
        streams[f'cam{i}_src'] = f'ffmpeg:/synthetic{i}.mp4#input=fixture#video=copy'
        streams[f'cam{i}'] = source(f'cam{i}_src',mode)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        config = root/'config.json'
        config.write_text(json.dumps({'api': {'listen':':1984'}, 'rtsp': {'listen':':8554'},
                                      'webrtc': {'listen':''}, 'streams':streams,
                                      'ffmpeg': {'fixture': '-stream_loop -1 -re -i {input}'}}))
        try:
            run(['docker','run','--pull=never','--detach','--name',name,'--read-only','--cpus=2',
                 '--cpuset-cpus','18-21','--memory','768m','--pids-limit','200','--runtime=runc',
                 '--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--cap-drop=ALL','--security-opt','no-new-privileges',
                 '--publish',f'127.0.0.1:{port}:1984',
                 # go2rtc hashes the input command. Give each producer a distinct mount.
                 *[arg for i in range(4) for arg in ('--mount',f'type=bind,src={fixture},dst=/synthetic{i}.mp4,readonly')],
                 '--mount',f'type=bind,src={config},dst=/config/go2rtc.json,readonly',
                 '--entrypoint','/bin/sh',IMAGE,'-c','exec timeout 50 go2rtc -c /config/go2rtc.json'],timeout=15)
            wait_ready(origin+'/api/streams')
            pid = int(run(['docker','inspect','--format','{{.State.Pid}}',name],timeout=6).stdout)
            cgroup = next(line[3:] for line in Path(f'/proc/{pid}/cgroup').read_text().splitlines() if line.startswith('0::'))
            counter = Path('/sys/fs/cgroup')/cgroup.lstrip('/')/'cpu.stat'
            clients = [(origin+f'/api/stream.mp4?src=cam{i}&duration=7',root/f'{i}.mp4') for i in range(4)]
            start = cpu_time(counter)
            wall = time.monotonic()
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(capture,clients))
            seconds = time.monotonic()-wall
            cpu = cpu_time(counter)-start
            originals = decoded_hashes(fixture)
            for entry,(_,file) in zip(results,clients):
                probe = run(['ffprobe','-v','error','-threads','1','-count_frames','-select_streams','v:0',
                             '-show_entries','stream=codec_name,width,height,nb_read_frames',
                             '-of','json',str(file)],timeout=8)
                stream = json.loads(probe.stdout)['streams'][0]
                entry['frames'] = int(stream['nb_read_frames'])
                if (stream['codec_name'],stream['width'],stream['height']) != ('h264',640,360) or entry['frames'] < 60:
                    raise RuntimeError(f'Failed frame check: {stream}')
                hashes = decoded_hashes(file)
                if len(hashes) != entry['frames'] or not originals:
                    raise RuntimeError('Incomplete frame hashes')
                matches, offset = sequence_match(hashes, originals)
                entry['exact_source_frames_in_sequence'] = matches
                entry['first_source_frame'] = offset if matches == len(hashes) else None
                if mode == 'direct' and entry['exact_source_frames_in_sequence'] != len(hashes):
                    raise RuntimeError(f'Direct path changed pixels or frame order: {entry}')
            return dict(mode=mode,elapsed_s=seconds,cpu_seconds=cpu,mean_cores=cpu/seconds,streams=results)
        except Exception:
            subprocess.run(['docker', 'logs', '--tail', '35', name], timeout=8)
            raise
        finally:
            subprocess.run(['docker','rm','--force',name],timeout=12,capture_output=True,check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    fixture = args.fixture.resolve(strict=True)
    image = run(['docker','image','inspect',IMAGE,'--format','{{.Id}}'],timeout=6).stdout.strip()
    result = dict(synthetic_only=True,image=IMAGE,image_id=image,fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),trials=[])
    def stop(*_):
        raise SystemExit(75)
    signal.signal(signal.SIGTERM,stop)
    for mode in MODES:
        row = measure(fixture,mode)
        result['trials'].append(row)
        args.output.write_text(json.dumps(result,indent=2)+'\n')
        print(mode,row['mean_cores'],flush=True)


if __name__ == '__main__':
    main()
