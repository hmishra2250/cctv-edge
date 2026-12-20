import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import prepare_appliance_trials as setup
from qualify_appliance import qualify


class PrepareTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'trial'
        hardware = dict(cpu_model='Test CPU', memory_kib=8192000, pci=[], render_nodes=[],
                        accelerator_nodes=[], coral_usb=[])
        for mock in (patch.object(setup, 'collect', return_value=hardware),
                     patch.object(setup.platform, 'system', return_value='Linux')):
            mock.start()
            self.addCleanup(mock.stop)

    def test_count_generates_three_incomplete_pairs_without_inventing_measurements(self):
        with patch('sys.argv', ['prepare', '--out', str(self.root), '--machine', 'test unit',
                                '--accelerator', 'GPU', '--fps', '3', '--count', '128']):
            setup.main()
        for i in range(1, 4):
            path = self.root/f'trial-{i}/trial.json'
            spec = json.loads(path.read_text())
            self.assertEqual(len(spec['recordings']), 128)
            self.assertEqual(spec['cameras']['cam_128'], 3)
            self.assertEqual(spec['recordings']['cam_1']['source'], '../cam_1-source.mp4')
            report = qualify(path)
            self.assertEqual(report['checks']['hardware']['status'], 'pass')
            self.assertEqual(report['status'], 'insufficient_evidence')

    def test_existing_results_cannot_be_replaced(self):
        setup.prepare(self.root, 'A', 'CPU', ['gate'], 2.5)
        with self.assertRaises(FileExistsError):
            setup.prepare(self.root, 'B', 'NPU', ['other'], 5)
        self.assertEqual(json.loads((self.root/'trial-1/trial.json').read_text())['cameras'], {'gate':2.5})

    def test_reject_invalid_inputs_before_creating_files(self):
        for cameras, fps in [(['../gate'], 1), (['gate','gate'], 1), (['gate'], float('nan'))]:
            with self.assertRaises(ValueError):
                setup.prepare(self.root, 'A', 'GPU', cameras, fps)
        with patch.object(setup.platform, 'system', return_value='Darwin'), self.assertRaises(ValueError):
            setup.prepare(self.root, 'A', 'GPU', ['gate'], 1)
        self.assertFalse(self.root.exists())
