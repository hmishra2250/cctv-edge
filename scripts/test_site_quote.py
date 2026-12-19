"""Quotation validation uses the existing planner and exercises local HTTP boundaries."""
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from plan_site import Site, plan
from site_quote import DEFAULTS, Handler, calculate, render, values_from_form


class QuoteTests(unittest.TestCase):
    def test_presets_match_planner(self):
        for count in (*range(1, 129), 129, 257, 425):
            self.assertEqual(calculate(dict(DEFAULTS, cameras=str(count))), plan(Site(cameras=count)))

    def test_nvr_disk_delta_and_custom_prices(self):
        body = urllib.parse.urlencode(dict(DEFAULTS, reuse_nvr='true', event_days='30',
                                          available_tb='.1', nvr_available_tb='1',
                                          compute_inr='10000', fixed_overhead_inr='2000',
                                          event_duty_factor='.1'))
        result = calculate(values_from_form(body))
        self.assertAlmostEqual(result['additional_edge_capacity_tb'], .224)
        self.assertEqual(result['additional_nvr_capacity_tb'], 0)
        self.assertEqual(result['estimated_total_inr'], 13120)
        html = render(values_from_form(body), result)
        self.assertIn('₹13,120', html)
        self.assertIn('Additional NVR capacity', html)

    def test_checkbox_can_be_cleared_and_optional_values_remain_unknown(self):
        values = values_from_form('cameras=8')
        self.assertEqual(values['reuse_nvr'], 'false')
        result = calculate(values)
        self.assertEqual(result['compute_price_source'], 'planning allowance')
        self.assertEqual(result['additional_edge_capacity_tb'], result['edge_capacity_tb'])

    def test_invalid_and_duplicate_input(self):
        for body in ('cameras=4&cameras=16', 'unknown=0', 'site_name=' + 'x' * 121):
            with self.assertRaises(ValueError):
                values_from_form(body)
        for change in ({'cameras': '0'}, {'cameras': '-1'}, {'cameras': '2.5'}, {'recorder_channels': '2.5'}, {'cameras_per_node': '0'}, {'recorder_mbps': '-1'}, {'peak_mbps': 'nan'}, {'recorder_mbps': '100'}, {'cameras': '128', 'cameras_per_node': '32'}, {'free_fraction': '1'}, {'compute_inr': 'nan'}, {'retention_days': '-1'}):
            with self.assertRaises(ValueError):
                calculate(dict(DEFAULTS, **change))

    def test_new_limits_use_numeric_types_and_total_site_cost(self):
        values = values_from_form('cameras=257&recorder_channels=32&recorder_mbps=100&peak_mbps=4&cameras_per_node=12&compute_inr=150000&reuse_nvr=true')
        expected = Site(cameras=257, recorder_channels=32, recorder_mbps=100,
                        peak_mbps=4, cameras_per_node=12, compute_inr=150000, reuse_nvr=True)
        with patch('site_quote.plan', wraps=plan) as shared:
            result = calculate(values)
            shared.assert_called_once_with(expected)
        self.assertEqual(result, plan(expected))
        self.assertEqual(result['compute_inr'], 150000)
        self.assertEqual(result['node_count'], 22)
        self.assertLessEqual(result['max_node_cameras'], 12)

    def test_blank_new_optional_limits_remain_none(self):
        values = values_from_form('cameras=129&recorder_channels=&recorder_mbps=&peak_mbps=')
        with patch('site_quote.plan', wraps=plan) as shared:
            calculate(values)
            site = shared.call_args.args[0]
        self.assertIsNone(site.recorder_channels)
        self.assertIsNone(site.recorder_mbps)
        self.assertIsNone(site.peak_mbps)
        self.assertEqual(site.cameras_per_node, 16)

    def test_arbitrary_count_and_recorder_layout_render_separately(self):
        for reuse in ('false', 'true'):
            values = dict(DEFAULTS, cameras='425', recorder_channels='32',
                          recorder_mbps='100', peak_mbps='4', reuse_nvr=reuse)
            result = calculate(values)
            html = render(values, result)
            self.assertIn('type="number" id="cameras"', html)
            self.assertIn('value="425"', html)
            self.assertIn('datalist id="camera-examples"', html)
            self.assertIn('value="96"', html)
            self.assertIn('Edge nodes', html)
            self.assertIn(result['node_layout'], html)
            self.assertIn('Peak recording ingress', html)
            self.assertIn('Spare usable channels', html)
            self.assertIn(result['recorder_layout'], html)
            self.assertIn('Required recorder layout' if reuse == 'true' else 'Recorder comparison', html)
            self.assertIn('Recorder purchase prices are excluded', html)

    def test_user_text_is_escaped(self):
        values = dict(DEFAULTS, site_name='<img src=x onerror=alert(1)>')
        html = render(values, calculate(values), error='<script>alert(1)</script>')
        self.assertNotIn('<img', html)
        self.assertNotIn('<script>alert(1)</script>', html)
        self.assertIn('&lt;img', html)
        self.assertIn('@media print', html)


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_local_page_and_post(self):
        with urllib.request.urlopen(self.url) as response:
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertIn('Calculate estimate', response.read().decode())
        with urllib.request.urlopen(self.url, data=b'cameras=16&compute_inr=25000') as response:
            self.assertIn('₹40,120', response.read().decode())

    def test_foreign_origin_and_host_rejected(self):
        for headers in ({'Origin': 'https://foreign.example'}, {'Host': 'foreign.example'}):
            request = urllib.request.Request(self.url, data=b'cameras=4', headers=headers)
            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(request)
            self.assertEqual(raised.exception.code, 403)
            raised.exception.close()

    def test_bad_form_returns_error_without_traceback(self):
        with self.assertRaises(urllib.error.HTTPError) as raised:
            urllib.request.urlopen(self.url, data=b'free_fraction=1')
        self.assertEqual(raised.exception.code, 400)
        self.assertIn('Check the assumptions', raised.exception.read().decode())
        raised.exception.close()
