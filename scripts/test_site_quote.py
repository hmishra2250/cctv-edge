"""Quotation validation uses the existing planner and exercises local HTTP boundaries."""
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from plan_site import Site, plan
from site_quote import DEFAULTS, Handler, calculate, render, values_from_form


class QuoteTests(unittest.TestCase):
    def test_presets_match_planner(self):
        for count in (2, 4, 8, 16):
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
        for change in ({'cameras': '3'}, {'cameras': '2.5'}, {'free_fraction': '1'}, {'compute_inr': 'nan'}, {'retention_days': '-1'}):
            with self.assertRaises(ValueError):
                calculate(dict(DEFAULTS, **change))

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
