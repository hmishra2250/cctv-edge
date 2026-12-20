import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from hardware_probe import collect, plans, runtime


class HardwareProbeTest(unittest.TestCase):
    def fixture(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name)

    def pci(self, root, address, vendor, device, klass, driver=None):
        path = root/'sys/bus/pci/devices'/address
        path.mkdir(parents=True)
        for name, value in [('vendor', vendor), ('device', device), ('class', klass)]:
            (path/name).write_text(value)
        if driver:
            dest = root/'sys/bus/pci/drivers'/driver
            dest.mkdir(parents=True, exist_ok=True)
            (path/'driver').symlink_to(dest)
        return path

    def test_cpu_only_does_not_invent_gpu_or_npu_from_cpu_name(self):
        root = self.fixture()
        (root/'proc').mkdir()
        (root/'proc/cpuinfo').write_text('model name\t: Intel Core Ultra Example\n')
        (root/'proc/meminfo').write_text('MemTotal:       16384000 kB\n')
        report = collect(root)
        self.assertEqual(report['memory_kib'], 16384000)
        self.assertIn('Core Ultra', report['cpu_model'])
        trial = plans(report)
        self.assertEqual([r['device'] for r in trial['detectors']], ['CPU'])
        self.assertEqual([r['backend'] for r in trial['decoders']], ['software'])
        self.assertEqual(trial['detectors'][0]['status'], 'candidate')

    def test_two_gpu_inventory_maps_actual_render_vendor_and_driver(self):
        root = self.fixture()
        intel = self.pci(root, '0000:00:02.0', '0x8086', '0xa788', '0x030000', 'i915')
        self.pci(root, '0000:01:00.0', '0x10de', '0x2820', '0x030000', 'nvidia')
        self.pci(root, '0000:00:1f.3', '0x8086', '0x1234', '0x040300')
        drm = root/'sys/class/drm/renderD129'
        drm.mkdir(parents=True)
        (drm/'device').symlink_to(intel)
        dev = root/'dev/dri/renderD129'
        dev.parent.mkdir(parents=True)
        dev.touch()
        report = collect(root)
        self.assertEqual(len(report['pci']), 2)
        self.assertEqual(report['pci'][0]['role'], 'integrated GPU candidate')
        self.assertEqual(report['render_nodes'][0]['driver'], 'i915')
        trial = plans(report)
        self.assertEqual({r['device'] for r in trial['detectors']}, {'CPU', 'GPU', 'NVIDIA'})
        vaapi = next(r for r in trial['decoders'] if r['backend'] == 'vaapi')
        self.assertTrue(vaapi['device'].endswith('/renderD129'))
        self.assertEqual(next(r for r in trial['detectors'] if r['device']=='GPU')['status'], 'candidate')

    def test_permission_denied_render_node_cannot_propose_vaapi(self):
        hardware = dict(pci=[], render_nodes=[dict(path='/dev/dri/renderD128',
            present=True, read_write=False, vendor_id='0x8086')], accelerator_nodes=[], coral_usb=[])
        self.assertEqual(len(plans(hardware)['decoders']), 1)
        self.assertEqual(len(plans(hardware)['detectors']), 1)

    def test_npu_is_separate_from_decode_and_needs_runtime_proof(self):
        root = self.fixture()
        self.pci(root, '0000:00:0b.0', '0x8086', '0x7d1d', '0x118000', 'intel_vpu')
        accel = root/'dev/accel/accel0'
        accel.parent.mkdir(parents=True)
        accel.touch()
        report = collect(root)
        self.assertEqual(len(report['accelerator_nodes']), 1)
        first = plans(report)
        self.assertEqual([d['backend'] for d in first['decoders']], ['software'])
        self.assertEqual(first['detectors'][1]['status'], 'candidate')
        detected = plans(report, dict(openvino=dict(devices=['CPU', 'NPU'])))
        self.assertEqual(detected['detectors'][1]['status'], 'runtime-listed')

    def test_accelerator_usb_ids_exclude_serial_and_other_usb(self):
        root = self.fixture()
        for name, vendor, product in [('1-1', '18d1', '9302'), ('1-2', 'ffff', '9302')]:
            path = root/'sys/bus/usb/devices'/name
            path.mkdir(parents=True)
            (path/'idVendor').write_text(vendor)
            (path/'idProduct').write_text(product)
            (path/'serial').write_text('private serial')
        report = collect(root)
        self.assertEqual(report['coral_usb'], [dict(vendor_id='18d1', product_id='9302')])
        self.assertNotIn('private serial', json.dumps(report))
        self.assertIn('edgetpu', [d['backend'] for d in plans(report)['detectors']])

    def test_hailo_and_amd_npu_are_independent_candidates(self):
        root = self.fixture()
        self.pci(root, '0000:03:00.0', '0x1e60', '0x2864', '0x0b4000', 'hailo_pci')
        self.pci(root, '0000:04:00.0', '0x1022', '0x17f0', '0x118000', 'amdxdna')
        trial = plans(collect(root))
        self.assertEqual({d['backend'] for d in trial['detectors']}, {'openvino', 'hailo8l', 'zmq'})
        self.assertEqual(len(trial['decoders']), 1)

    @patch('hardware_probe.subprocess.run')
    def test_runtime_is_bounded_and_missing_modules_are_explicit(self, run):
        run.return_value.stdout = '{"openvino":{"error":"ModuleNotFoundError"}}'
        self.assertIn('error', runtime('/existing/python')['openvino'])
        self.assertEqual(run.call_args.args[0][:2], ['/existing/python', '-c'])
        self.assertEqual(run.call_args.kwargs['timeout'], 25)
        for failure in [FileNotFoundError(), subprocess.TimeoutExpired('python', 25)]:
            run.side_effect = failure
            self.assertIn('error', runtime())

    @patch('hardware_probe.subprocess.run')
    def test_default_collection_never_calls_external_commands(self, run):
        collect(self.fixture())
        run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
