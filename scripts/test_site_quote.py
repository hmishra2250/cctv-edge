"""Quotation validation uses the existing planner and exercises local HTTP boundaries."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from plan_site import Site, plan
from site_quote import field_report, FIXTURE_SHA256, lab_comparison, DEFAULTS, Handler, calculate, render, values_from_form, compare_paste, bounded_numeric
from compare_recorders import COLUMNS


class QuoteTests(unittest.TestCase):
    def test_dated_price_example_is_opt_in(self):
        from pathlib import Path
        sample = (Path(__file__).resolve().parents[1] / 'docs' / 'india-retail-sample.csv').read_text()
        self.assertEqual(DEFAULTS['vendor_csv'], '')
        self.assertIn('id="retail-example"', render(result=calculate(DEFAULTS)))
        prices = compare_paste(dict(DEFAULTS, vendor_csv=sample, cameras='5', retention_days='14'))
        self.assertEqual([v["total_inr"] for v in prices["ranked"]], ["17828", "23319", "33596", "44578"])
        self.assertTrue(all("Example 20 Dec 2026" in v["sku"] for v in prices["ranked"]))

    def test_disk_price_changes_when_five_feeds_outgrow_two_tb(self):
        from pathlib import Path
        from site_quote import comparison_html
        sample = (Path(__file__).resolve().parents[1] / 'docs' / 'india-retail-sample.csv').read_text()
        values = dict(DEFAULTS, vendor_csv=sample, cameras='5', retention_days='14', peak_mbps='4')
        self.assertIn('5.8% extra capacity', comparison_html(compare_paste(values)))
        for rate, best in [('2.11', '17828'), ('2.12', '23319')]:
            prices = compare_paste(dict(values, bitrate_mbps=rate))
            self.assertEqual(prices['ranked'][0]['total_inr'], best)

    def test_lab_comparison_is_optional_escaped_and_does_not_set_a_price(self):
        fields = dict(DEFAULTS, cameras='17', detect_fps='5', regions_per_frame='2')
        original = calculate(fields)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'lab.json'
            self.assertEqual(lab_comparison(fields, source), '')
            source.write_text('{}')
            self.assertIn('unavailable', lab_comparison(fields, source))
            trial = dict(model='<tag>', device='igpu', backend='openvino', precision='FP32',
                         matched=25, small=1, fp=2, p95_ms=35)
            source.write_text(json.dumps(dict(schema=1, images=24, people=57, small=26,
                                              trials=[trial, dict(trial, p95_ms=222)])))
            rendered = lab_comparison(fields, source)
            self.assertIn('&lt;tag&gt;', rendered)
            self.assertIn('<td>9</td>', rendered)
            self.assertIn('Over budget', rendered)
            self.assertNotIn('<tag>', rendered)
        self.assertEqual(calculate(fields), original)

    def test_import_label_and_snapshot_survive_file_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'lab.json'
            trial = dict(model='<detector>', device='igpu', backend='openvino', precision='FP32',
                         matched=25, small=1, fp=2, p95_ms=35)
            valid = dict(schema=1, images=24, people=57, small=26, fixture_sha256=FIXTURE_SHA256,
                         trials=[trial])
            source.write_text(json.dumps(valid))
            field = field_report(source, 'N150 <test>')
            source.unlink()
            html = render(DEFAULTS, calculate(DEFAULTS), field=field)
            self.assertIn('N150 &lt;test&gt;', html)
            self.assertIn('&lt;detector&gt; · Intel GPU', html)
            self.assertNotIn('i7-14700HX', html)
            for invalid in (dict(valid, fixture_sha256='wrong'), dict(valid, trials=[]),
                            dict(valid, trials=[dict(trial, p95_ms=float('nan'))]),
                            dict(valid, trials=[dict(trial, matched=58)]),
                            dict(valid, trials=[dict(trial, device='bad')])):
                source.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    field_report(source, 'N150')

    def test_detection_measurement_changes_node_layout(self):
        fields = dict(DEFAULTS, cameras='17', detector_p95_ms='35', detect_fps='5', regions_per_frame='2')
        values = values_from_form(urllib.parse.urlencode(fields))
        result = calculate(values)
        self.assertEqual(result['node_count'], 9)
        self.assertIn('700.0 ms/s', render(values, result))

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


class VendorPasteTests(unittest.TestCase):
    csv = ','.join(COLUMNS) + '\nFictional,16,100,100,2,4,10000,5000\n'

    def test_mixed_savings_only_when_cheaper_and_escaped(self):
        from pathlib import Path
        from site_quote import comparison_html
        sample = (Path(__file__).resolve().parents[1] / 'docs' / 'india-retail-sample.csv').read_text()
        values = dict(DEFAULTS, cameras='9', bitrate_mbps='2', peak_mbps='4', retention_days='14',
                      vendor_csv=sample.replace('CP-UNR-104F1', '<img src=x>'))
        html = comparison_html(compare_paste(values))
        self.assertIn('₹34,626.00', html)
        self.assertIn('₹1,030.00 below', html)
        self.assertNotIn('<img src=x>', html)
        self.assertIn('5.8% extra capacity', html.split('class="vendor-card"')[0])
        self.assertNotIn('Mixed recorder alternative', comparison_html(compare_paste(dict(values, cameras='5'))))

    def test_shared_allocator_and_escaped_paste(self):
        values = dict(DEFAULTS, cameras='15', retention_days='14', vendor_csv=self.csv)
        result = compare_paste(values)
        self.assertEqual(result['ranked'][0]['total_inr'], '20000')
        self.assertEqual(result['ranked'][0]['units'], 1)
        self.assertEqual(result['ranked'][0]['disks'], 2)
        bad_name = self.csv.replace('Fictional', '</textarea><img src=x>')
        values['vendor_csv'] = bad_name
        html = render(values, calculate(values), comparison=compare_paste(values))
        self.assertNotIn('<img src=x>', html)
        self.assertIn('&lt;img', html)
        self.assertIn('₹20,000.00', html)
        self.assertIn('Independent comparison for continuous video', html)

    def test_work_limits_apply_only_to_optional_comparison(self):
        for changes in ({'cameras': '513'}, {'vendor_csv': 'x' * 8193},
                        {'vendor_csv': self.csv +
                         ('Fictional,16,100,100,2,4,10000,5000\n' * 8)},
                        {'retention_days': '1e999'}):
            with self.assertRaises(ValueError):
                compare_paste({**DEFAULTS, 'vendor_csv': self.csv, **changes})
        self.assertIsNone(compare_paste(dict(DEFAULTS, cameras='2000')))
        self.assertEqual(calculate(dict(DEFAULTS, cameras='2000'))['cameras'], 2000)

    def test_bad_specs_and_unpriced_rows_are_reported(self):
        data = self.csv + 'MissingPrice,16,100,100,2,4,,5000\nHugeExponent,16,1e999,100,2,4,10000,5000\n'
        report = compare_paste(dict(DEFAULTS, vendor_csv=data))
        self.assertEqual(len(report['ranked']), 1)
        self.assertEqual(len(report['excluded']), 2)
        for token in ('1e100', '1e-7', '0.0000001', 'nan', '-1', '2' * 33, '1000000001'):
            with self.assertRaises(ValueError):
                bounded_numeric(token)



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

    def test_web_comparison_errors_preserve_main_plan(self):
        values = dict(DEFAULTS, cameras='600', vendor_csv=VendorPasteTests.csv)
        request = urllib.parse.urlencode(values).encode()
        with urllib.request.urlopen(self.url, data=request) as response:
            html = response.read().decode()
        self.assertIn('id="result"', html)
        self.assertIn('Vendor comparison needs attention', html)
        self.assertIn('supports up to 512 cameras', html)
        values.update(cameras='15', retention_days='14')
        with urllib.request.urlopen(self.url, data=urllib.parse.urlencode(values).encode()) as response:
            self.assertIn('₹20,000.00', response.read().decode())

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
