#!/usr/bin/env python3
"""Read local Linux hardware evidence and propose isolated Frigate trials."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

VENDORS = {'0x8086': 'Intel', '0x10de': 'NVIDIA', '0x1002': 'AMD',
           '0x1e60': 'Hailo', '0x1ac1': 'Global Unichip / possible Coral'}
USB_CORAL = {('18d1', '9302'), ('1a6e', '089a')}


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def children(path, pattern='*'):
    try:
        return sorted(path.glob(pattern))
    except OSError:
        return []


def driver(path):
    try:
        link = path / 'driver'
        return link.resolve(strict=True).name if link.is_symlink() else None
    except OSError:
        return None


def node(path):
    return dict(path=str(path), read_write=os.access(path, os.R_OK | os.W_OK))


def collect(root=Path('/')):
    """Sysfs IDs are evidence only. No driver loading, streams or GPU commands."""
    root = Path(root)
    pci = []
    for path in children(root/'sys/bus/pci/devices'):
        klass = read(path/'class').lower()
        vendor, device = read(path/'vendor').lower(), read(path/'device').lower()
        bound = driver(path)
        if not (klass.startswith('0x03') or klass.startswith('0x12') or
                vendor == '0x1e60' or (vendor, device) == ('0x1ac1', '0x089a') or
                bound in ('intel_vpu', 'amdxdna')):
            continue
        role = 'display or compute device'
        if vendor == '0x8086' and path.name.endswith(':00:02.0'):
            role = 'integrated GPU candidate'
        elif vendor == '0x10de' and klass.startswith('0x03'):
            role = 'discrete GPU candidate'
        pci.append(dict(address=path.name, vendor_id=vendor, device_id=device,
                        vendor=VENDORS.get(vendor, 'Unknown'), class_id=klass,
                        driver=bound, role=role))
    drm = []
    for path in children(root/'sys/class/drm', 'renderD*'):
        device = path/'device'
        dev = root/'dev/dri'/path.name
        drm.append(dict(**node(dev), vendor_id=read(device/'vendor').lower(),
                        driver=driver(device), present=dev.exists()))
    accelerators = []
    for pattern in ('accel/accel*', 'apex_*', 'hailo*', 'rknpu*'):
        accelerators.extend(node(p) for p in children(root/'dev', pattern))
    coral_usb = []
    for path in children(root/'sys/bus/usb/devices'):
        pair = read(path/'idVendor').lower(), read(path/'idProduct').lower()
        if pair in USB_CORAL:
            coral_usb.append(dict(vendor_id=pair[0], product_id=pair[1]))
    cpu = read(root/'proc/cpuinfo')
    model = next((line.split(':', 1)[1].strip() for line in cpu.splitlines()
                  if line.startswith('model name') and ':' in line), None)
    mem = read(root/'proc/meminfo')
    memory = next((int(line.split()[1]) for line in mem.splitlines()
                   if line.startswith('MemTotal:') and line.split()[1].isdigit()), None)
    return dict(pci=pci, render_nodes=drm, accelerator_nodes=accelerators,
                coral_usb=coral_usb, cpu_model=model, memory_kib=memory)


RUNTIME_CODE = '''import json
result = {}
try:
    import openvino as ov
    result['openvino'] = {'version': ov.__version__, 'devices': ov.Core().available_devices}
except Exception as e:
    result['openvino'] = {'error': type(e).__name__}
try:
    import onnxruntime as ort
    result['onnxruntime'] = {'version': ort.__version__, 'providers': ort.get_available_providers()}
except Exception as e:
    result['onnxruntime'] = {'error': type(e).__name__}
print(json.dumps(result))
'''


def runtime(python=sys.executable):
    """Optional discovery in the selected environment. Does not compile a model."""
    try:
        result = subprocess.run([python, '-c', RUNTIME_CODE], capture_output=True,
                                text=True, timeout=25, check=True)
        data = json.loads(result.stdout)
        if not isinstance(data, dict):
            raise ValueError('Unexpected runtime report')
        return data
    except (OSError, subprocess.SubprocessError, ValueError):
        return dict(error='Runtime discovery failed or exceeded 25 seconds')


def plans(hardware, runtimes=None):
    """Keep detection and decoding independent. Every plan requires replay proof."""
    runtimes = runtimes or {}
    devices = runtimes.get('openvino', {}).get('devices', [])
    devices = devices if isinstance(devices, list) else []
    providers = runtimes.get('onnxruntime', {}).get('providers', [])
    providers = providers if isinstance(providers, list) else []
    pci = hardware['pci']
    accessible = [n for n in hardware['render_nodes'] if n['present'] and n['read_write']]
    decoders = [dict(backend='software', status='baseline', preset=None,
                     requires='Measure decode CPU and source frame coverage.')]
    for n in accessible:
        if n['vendor_id'] in ('0x8086', '0x1002'):
            decoders.append(dict(backend='vaapi', status='candidate', preset='preset-vaapi',
                device=n['path'], requires='Pass this render node into the container. Test codec, profile and driver with the same clip.'))
    if any(p['vendor_id'] == '0x10de' for p in pci):
        decoders.append(dict(backend='nvidia', status='candidate', preset='preset-nvidia',
            requires='NVIDIA driver and container runtime, explicit GPU access and supported source codec.'))
    detectors = [dict(backend='openvino', device='CPU', status='runtime-listed' if 'CPU' in devices else 'candidate',
        requires='OpenVINO CPU runtime in the selected Frigate image and a compatible model. Benchmark two threads against one before increasing concurrency.')]
    intel_render = any(n['vendor_id'] == '0x8086' for n in accessible)
    if intel_render or any(str(d).startswith('GPU') for d in devices):
        detectors.append(dict(backend='openvino', device='GPU',
            status='runtime-listed' if any(str(d).startswith('GPU') for d in devices) else 'candidate',
            requires='Verify the OpenVINO device identity inside the container. Test compile and inference with the exact deployed model.'))
    if any(p['driver'] == 'intel_vpu' for p in pci) or any(str(d).startswith('NPU') for d in devices):
        detectors.append(dict(backend='openvino', device='NPU',
            status='runtime-listed' if any(str(d).startswith('NPU') for d in devices) else 'candidate',
            requires='Compatible host NPU firmware, intel_vpu driver, accel node access, matching Frigate runtime and supported model operations.'))
    if any(p['vendor_id'] == '0x10de' for p in pci):
        detectors.append(dict(backend='onnx', device='NVIDIA',
            status='runtime-listed' if 'TensorrtExecutionProvider' in providers else 'candidate',
            requires='Matching Frigate -tensorrt image and NVIDIA container access. Confirm provider selection and model compile in startup logs.'))
    if hardware['coral_usb'] or any((p['vendor_id'], p['device_id']) == ('0x1ac1', '0x089a') for p in pci):
        detectors.append(dict(backend='edgetpu', device='USB or PCIe', status='candidate',
            requires='Confirm transport, device mapping and EdgeTPU runtime. Use a model compiled for EdgeTPU and matching labels.'))
    if any(p['vendor_id'] == '0x1e60' for p in pci) or any(Path(n['path']).name.startswith('hailo') for n in hardware['accelerator_nodes']):
        detectors.append(dict(backend='hailo8l', device='PCIe', status='candidate',
            requires='Match Hailo-8 or Hailo-8L compiled HEF, host driver and container runtime.'))
    if any(p['driver'] == 'amdxdna' for p in pci):
        detectors.append(dict(backend='zmq', device='AMD XDNA', status='community candidate',
            requires='Version-specific community sidecar and supported model. Separate qualification from built-in Frigate detectors.'))
    if any(Path(n['path']).name.startswith('rknpu') for n in hardware['accelerator_nodes']):
        detectors.append(dict(backend='rknn', device='Rockchip', status='community candidate',
            requires='Supported board, Rockchip-specific image/runtime and RKNN model. Confirm current Frigate support.'))
    return dict(decoders=decoders, detectors=detectors,
        selection='Compare each viable decoder and detector separately, then measure the combined pipeline under simultaneous recording, viewing and export.',
        quality_gate='Same labelled replay, source pixel/packet and time coverage checks, per-camera event misses and false alarms, queue delay and sustained temperatures. No setting guarantees every event.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', action='store_true', help='Discover OpenVINO devices and ONNX providers. May wake accelerators.')
    parser.add_argument('--python', default=sys.executable, help='Existing Python environment used by --runtime')
    args = parser.parse_args()
    hardware = collect()
    runtimes = runtime(args.python) if args.runtime else dict(status='not requested')
    result = dict(schema_version=1, platform=platform.system(), hardware=hardware,
                  runtimes=runtimes, trials=plans(hardware, runtimes),
                  scope='Local inventory only. Runtime-listed means enumerated, without model compilation, decoding or deployment validation.')
    if platform.system() != 'Linux':
        result['notice'] = 'Linux sysfs inventory unavailable here. Run on the Linux installation host or its intended container.'
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
