#!/usr/bin/env python3
"""Local CCTV quotation form backed by plan_site, without external services."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import io
import json
import re
import threading
from dataclasses import asdict, replace
from datetime import datetime
from html import escape
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from plan_site import Site, plan, topology
from compare_recorders import COLUMNS, Recorder, compare, compare_mixed, number

# Labels and form constraints only. Calculations and validation live in plan_site.
FIELDS = (
    ('bitrate_mbps', 'Average recording bitrate per camera · Mbps', '0.001', None),
    ('peak_mbps', 'Peak recording bitrate per camera · Mbps', '0.001', None),
    ('recorder_channels', 'Channels per recorder · optional limit', '1', None),
    ('recorder_mbps', 'Ingress limit per recorder · Mbps', '0.001', None),
    ('cameras_per_node', 'Maximum cameras per edge node · planning assumption', '1', None),
    ('detector_p95_ms', 'Measured detector p95 per region · ms', '0.001', None),
    ('detect_fps', 'Detection frames per second per camera', '0.001', '1000'),
    ('regions_per_frame', 'Busy regions per frame', '1', '10000'),
    ('detector_reserve', 'Detector time reserved · fraction', '0.01', '0.99'),
    ('retention_days', 'Base retention · days', '1', None),
    ('event_days', 'Event retention · days', '1', None),
    ('duty_factor', 'Motion retained fraction · 0 to 1', '0.01', '1'),
    ('event_duty_factor', 'Event retained fraction · 0 to 1', '0.01', '1'),
    ('free_fraction', 'Free disk allowance · 0 to below 1', '0.01', '0.99'),
    ('available_tb', 'Existing edge disk allocation · decimal TB', '0.01', None),
    ('nvr_available_tb', 'Existing NVR disk allocation · decimal TB', '0.01', None),
    ('compute_inr', 'Total site compute quotation · INR', '1', None),
    ('storage_inr_per_tb', 'Storage allowance per decimal TB · INR', '1', None),
    ('fixed_overhead_inr', 'Cameras, power, install, support and tax · INR', '1', None),
)
OPTIONAL = {'detector_p95_ms', 'available_tb', 'nvr_available_tb', 'compute_inr', 'recorder_channels', 'recorder_mbps', 'peak_mbps'}
INTEGERS = {'regions_per_frame', 'recorder_channels', 'cameras_per_node'}
PRESETS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128)
DEFAULTS = {k: '' if v is None else str(v) for k, v in asdict(Site()).items()}
DEFAULTS['site_name'] = ''
DEFAULTS['vendor_csv'] = ''
COMPARE_LOCK = threading.BoundedSemaphore(1)
MAX_VENDOR_BYTES = 8192
MAX_VENDOR_ROWS = 8
MAX_COMPARE_CAMERAS = 512


def values_from_form(body):
    values = DEFAULTS.copy()
    parsed = parse_qs(body, keep_blank_values=True, max_num_fields=30)
    if set(parsed) - set(DEFAULTS) or any(len(v) != 1 for v in parsed.values()):
        raise ValueError('Use one value for each field.')
    values.update({k: v[0] for k, v in parsed.items()})
    values['reuse_nvr'] = 'true' if parsed.get('reuse_nvr') == ['true'] else 'false'
    if len(values['site_name']) > 120:
        raise ValueError('Site name must have at most 120 characters.')
    return values


def calculate(values):
    kwargs = {name: None if name in OPTIONAL and values[name] == '' else (int(values[name]) if name in INTEGERS else float(values[name]))
              for name, *_ in FIELDS}
    kwargs.update(cameras=int(values['cameras']), mode=values['mode'],
                  reuse_nvr=values['reuse_nvr'] == 'true')
    return plan(Site(**kwargs))


def bounded_numeric(text):
    """Validate before Decimal/Fraction construction and integer allocation."""
    token = text.strip()
    if len(token) > 32 or not re.fullmatch(r'[+]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?', token):
        raise ValueError('Comparison numbers need at most 32 characters and a decimal exponent from -6 to 6.')
    if 'e' in token.lower() and abs(int(token.lower().split('e')[1])) > 6:
        raise ValueError('Comparison decimal exponents must be between -6 and 6.')
    value = Decimal(token)
    if value > Decimal('1000000000') or value.as_tuple().exponent < -6:
        raise ValueError('Comparison numbers must be at most one billion with at most six decimal places.')
    return token


def compare_paste(values):
    text = values.get('vendor_csv', '').strip()
    if not text:
        return None
    if len(text.encode('utf-8')) > MAX_VENDOR_BYTES:
        raise ValueError('Vendor CSV is limited to 8 KiB. Use the CLI for a larger comparison.')
    cameras = int(values['cameras'])
    if cameras > MAX_COMPARE_CAMERAS:
        raise ValueError('Web vendor comparison supports up to 512 cameras. The site estimate remains available. Use the CLI for larger packages.')
    if cameras <= 0:
        raise ValueError('Camera count must be positive.')
    for name in ('bitrate_mbps', 'peak_mbps', 'retention_days', 'free_fraction'):
        if values[name] != '':
            bounded_numeric(values[name])
    reader = csv.DictReader(io.StringIO(text, newline=''))
    if set(reader.fieldnames or ()) != set(COLUMNS) or len(reader.fieldnames) != len(COLUMNS):
        raise ValueError('CSV columns must be ' + ', '.join(COLUMNS))
    vendors, excluded = [], []
    for index, row in enumerate(reader, 1):
        if index > MAX_VENDOR_ROWS:
            raise ValueError('Web vendor comparison supports at most eight option rows. Use the CLI for more.')
        sku = (row.get('sku') or '').strip()
        try:
            if None in row or any(row.get(key) is None for key in COLUMNS):
                raise ValueError('Row has the wrong number of fields.')
            if not sku or len(sku) > 120 or any(ord(char) < 32 for char in sku):
                raise ValueError('SKU must contain 1 to 120 printable characters.')
            if not row['recorder_inr'].strip() or not row['disk_inr'].strip():
                raise ValueError('Unpriced option excluded.')
            vendors.append(Recorder(sku, **{
                key: number(bounded_numeric(row[key]), integer=key in {'channels', 'bays'},
                            price=key in {'recorder_inr', 'disk_inr'})
                for key in COLUMNS if key != 'sku'}))
        except (ValueError, InvalidOperation, TypeError) as error:
            excluded.append({'row': index + 1, 'sku': sku, 'reason': str(error)})
    if not COMPARE_LOCK.acquire(blocking=False):
        raise ValueError('Another vendor comparison is running. Calculate again after it finishes.')
    try:
        shared = plan(Site(cameras=1, bitrate_mbps=float(values['bitrate_mbps']),
                           retention_days=float(values['retention_days']),
                           free_fraction=float(values['free_fraction']), reuse_nvr=True, compute_inr=0))
        if float(values['retention_days']) <= 0:
            raise ValueError('Vendor comparison requires a positive continuous retention horizon.')
        peak = float(values['peak_mbps'] or values['bitrate_mbps'])
        options = [compare(item, cameras, shared['nvr_capacity_tb'], peak) for item in vendors]
        mixed = compare_mixed(vendors, cameras, shared['nvr_capacity_tb'], peak)
    finally:
        COMPARE_LOCK.release()
    return {'mixed': mixed, 'ranked': sorted((item for item in options if item['status'] == 'priced'),
                             key=lambda item: (Decimal(item['total_inr']), item['units'], item['disks'], item['sku'])),
            'infeasible': [item for item in options if item['status'] != 'priced'], 'excluded': excluded}


def margin_note(option):
    margins = [g['installed_capacity_tb_each'] / g['required_capacity_tb_each'] - 1
               for g in option['assignments'] if g['required_capacity_tb_each'] > 0]
    if not margins or min(margins) >= 0.1:
        return ''
    return (f'<p class="note"><strong>Thin storage margin.</strong> The tightest recorder has '
            f'{max(0, min(margins)):.1%} extra capacity above the requirement including the free-space reserve. '
            'Check measured night bitrate, audio and filesystem overhead before quoting.</p>')


def comparison_html(report, error=None):
    esc = lambda value: escape(str(value), quote=True)
    if error:
        return '<section class="vendor-result"><h3>Vendor comparison needs attention</h3><p role="alert">' + esc(error) + '</p></section>'
    if report is None:
        return ''
    html = '<section class="vendor-result"><h3>Continuous recorder packages</h3><p>Independent comparison for continuous video over the base retention days. Each price covers the complete new recorder and disk package. These alternatives are excluded from the site estimate total above.</p>'
    if not report['ranked']:
        html += '<p>No priced feasible package could be ranked.</p>'
    mixed = report.get('mixed')
    if mixed and report['ranked']:
        savings = Decimal(report['ranked'][0]['total_inr']) - Decimal(mixed['total_inr'])
        if savings > 0:
            html += (f'<article class="mixed-package"><h4>Mixed recorder alternative</h4>'
                     f'<p><strong>₹{Decimal(mixed["total_inr"]):,.2f}</strong> · ₹{savings:,.2f} below the lowest single-package option</p><ul>')
            for group in mixed['assignments']:
                html += (f'<li>{group["units"]} × {esc(group["sku"])} · ₹{Decimal(group["subtotal_inr"]):,.2f}'
                         f'<br>Per recorder · {group["cameras_each"]} cameras · {group["disks_each"]} disk(s) · '
                         f'{group["required_capacity_tb_each"]:.3f} TB required / {group["installed_capacity_tb_each"]:.3f} TB installed'
                         f' · {group["peak_mbps_each"]:.2f} peak Mbps</li>')
            html += ('</ul>' + margin_note(mixed) + '<p>Confirm stock, interoperability and any separate management costs. '
                     'The archive connector currently targets one recorder per installation.</p></article>')
    for index, option in enumerate(report['ranked'], 1):
        html += '<article class="vendor-card"><h4>' + str(index) + '. ' + esc(option['sku']) + '</h4><p><strong>₹' + esc(f"{Decimal(option['total_inr']):,.2f}") + '</strong> · ' + str(option['units']) + ' recorders · ' + str(option['disks']) + ' disks</p><p>Limiting inputs — ' + esc(', '.join(option['bottlenecks'])) + '</p><ul>'
        for group in option['assignments']:
            html += '<li>' + str(group['units']) + ' units × ' + str(group['cameras_each']) + ' cameras and ' + str(group['disks_each']) + ' disks each. Per unit ' + f"{group['required_capacity_tb_each']:,.3f} TB required / {group['installed_capacity_tb_each']:,.3f} TB installed, {group['peak_mbps_each']:,.2f} peak Mbps." + '</li>'
        html += '</ul>'
        html += margin_note(option)
        html += '<details open><summary>Supplied specs and price breakdown</summary><dl>'
        for label, value in {**option['specification'], 'recorder_unit_INR': option['recorder_inr'], 'disk_unit_INR': option['disk_inr'], 'recorders_total_INR': option['recorder_total_inr'], 'disks_total_INR': option['disk_total_inr']}.items():
            html += '<div><dt>' + esc(label.replace('_', ' ')) + '</dt><dd>' + esc(value) + '</dd></div>'
        html += '</dl></details></article>'
    for label in ('infeasible', 'excluded'):
        if report[label]:
            html += '<h4>' + label.capitalize() + '</h4><ul>' + ''.join('<li>' + esc(item['sku']) + ' — ' + esc(item['reason']) + '</li>' for item in report[label]) + '</ul>'
    return html + '<p class="note">Confirm supplied specifications, supported disks, write speed, taxes and warranty. No existing-equipment credits or RAID are included. Numbered packages each use one vendor row. Audio, exports, filesystem overhead and redundancy need separate allowance. Peak defaults to average if left blank.</p></section>'


FIXTURE_SHA256 = 'c05fd9f611112abf591eae3b9831d4023eb6091727c30e0480b7e16adf0ec274'


def field_report(path, machine):
    if not machine or not machine.strip() or len(machine) > 100:
        raise ValueError('Supply a machine label of 1–100 characters.')
    with path.open('rb') as stream:
        raw = stream.read(262145)
    if len(raw) > 262144:
        raise ValueError('Detector report exceeds 256 KiB.')
    report = json.loads(raw)
    if (not isinstance(report, dict) or report.get('fixture_sha256') != FIXTURE_SHA256
            or not isinstance(report.get('trials'), list) or not 1 <= len(report['trials']) <= 256):
        raise ValueError('Expected a detector report from the pinned 24-image fixture.')
    for trial in report['trials']:
        if not isinstance(trial, dict) or not all(
                isinstance(trial.get(k), str) and 1 <= len(trial[k].strip()) <= 120
                for k in ('device', 'model', 'precision', 'backend')):
            raise ValueError('Missing or invalid detector trial label.')
    validate_trials(report)
    return (machine.strip(), report)


def validate_trials(report):
    if tuple(report.get(k) for k in ('schema', 'images', 'people', 'small')) != (1, 24, 57, 26):
        raise ValueError('Unexpected fixture')
    for r in report.get('trials', []):
        latency = r.get('p95_ms')
        if (r.get('device') not in ('cpu', 'igpu', 'cuda')
                or type(latency) not in (int, float) or not .001 <= latency <= 1e6
                or any(type(r.get(key)) is not int or r[key] < 0 for key in ('matched','small','fp'))
                or r['matched'] > 57 or r['small'] > min(r['matched'], 26) or r['matched']-r['small'] > 31):
            raise ValueError('Invalid measurement')


def lab_comparison(values, source=None, *, field=None):
    """Show an offline what-if. Never change the priced plan or supplied detector time."""
    source = source or Path(__file__).resolve().parents[1] / 'docs/benchmarks/detector-lab.json'
    if not field and not source.is_file():
        return ''
    try:
        report = field[1] if field else json.loads(source.read_text(encoding='utf-8'))
        validate_trials(report)
        labels = {'cpu': 'CPU', 'igpu': 'Intel UHD', 'cuda': 'RTX 4070 Laptop'}
        if field:
            labels = {'cpu': 'CPU', 'igpu': 'Intel GPU', 'cuda': 'CUDA'}
        trials = sorted(report['trials'], key=lambda r: (r['device'], r['p95_ms']))
        rows = []
        site = Site(cameras=int(values['cameras']), cameras_per_node=int(values['cameras_per_node']),
                    detect_fps=float(values['detect_fps']), regions_per_frame=int(values['regions_per_frame']),
                    detector_reserve=float(values['detector_reserve']))
        for r in trials:
            latency = r['p95_ms']
            try:
                nodes = topology(replace(site, detector_p95_ms=latency))['node_count']
            except ValueError:
                nodes = 'Over budget'
            title = f"{r['model']} · {labels[r['device']]} · {r['backend']} · {r['precision']}"
            cells = (title, f'{latency:.2f}', r['matched'], r['small'], r['fp'], nodes)
            rows.append('<tr>' + ''.join('<td>'+escape(str(v))+'</td>' for v in cells) + '</tr>')
        if not rows:
            return ''
    except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError):
        return '<p class="note lab">Detector comparison unavailable. Check the local benchmark file.</p>'
    origin = ('Imported machine measurements · ' + escape(field[0]) + '. Verify the hardware and runtime against the trial log.'
              if field else 'These times came from an i7-14700HX laptop, Intel UHD and an RTX 4070 Laptop, '
              'with different CPU quotas. Test the installation hardware separately.')
    return ('<details class="lab"><summary>Compare detector trials for this site</summary>'
            '<p>Illustrative only. Prices and quote inputs stay unchanged. ' + origin + '</p>'
            '<p>Each row uses your detection FPS, regions, time reserve and camera limit. '
            'A tiled call already includes its five passes. Over budget means even one busy feed exceeds the allowance.</p>'
            '<div class="lab-scroll" tabindex="0" role="region" aria-label="Lab results by detector">'
            '<table><caption>24 public images · 57 people including 26 under 64 pixels · FP means false positives</caption>'
            '<thead><tr><th>Model and device</th><th>p95 ms</th><th>Found</th><th>Small</th><th>FP</th><th>Hosts</th></tr></thead>'
            '<tbody>'+''.join(rows)+'</tbody></table></div><p class="note">No stream decoding, tracking or site footage. '
            'Verify license, runtime integration, missed incidents and false alarms before selecting a model.</p></details>')


def render(values=None, result=None, error=None, comparison=None, comparison_error=None, *, field=None):
    values = values or DEFAULTS
    esc = lambda value: escape(str(value), quote=True)
    select = lambda name, options: '<select name="' + name + '" id="' + name + '">' + ''.join(
        '<option value="' + str(v) + '"' + (' selected' if str(v) == values[name] else '') + '>' + str(v) + '</option>'
        for v in options) + '</select>'
    controls = '<label for="site_name">Site reference <span>Optional · kept in this page only</span><input id="site_name" name="site_name" maxlength="120" value="' + esc(values['site_name']) + '"></label>'
    controls += '<label for="cameras">Total cameras<span>Any positive whole number</span><input type="number" id="cameras" name="cameras" min="1" step="1" required list="camera-examples" value="' + esc(values['cameras']) + '"><datalist id="camera-examples">' + ''.join(f'<option value="{count}"></option>' for count in PRESETS) + '</datalist></label>'
    controls += '<label for="mode">Base retention policy' + select('mode', ('continuous', 'motion', 'events')) + '</label>'
    controls += '<label class="check"><input type="checkbox" name="reuse_nvr" value="true"' + (' checked' if values['reuse_nvr'] == 'true' else '') + '> Reuse NVR for continuous recording</label>'
    for name, label, step, maximum in FIELDS:
        hints = {
            'detector_p95_ms': 'Blank keeps the manual camera limit. Use timings from the proposed device.',
            'detect_fps': 'Used only with measured latency. Does not change the recording FPS.',
            'regions_per_frame': 'At simultaneous motion. Include extra crops if timed separately.',
            'detector_reserve': '0.30 leaves 30% free for bursts. Assumes one serial worker per node.',
            'compute_inr': 'Total for all edge nodes. Blank uses the planner allowance.',
            'recorder_channels': 'Independent of camera count. Blank lets the planner choose a tier.',
            'recorder_mbps': 'Requires a channel rating. Blank means bandwidth is unverified.',
            'peak_mbps': 'Measured busy-scene maximum. Blank uses the planner assumption.',
            'cameras_per_node': 'Split the site into nodes. Above 16 allocated per host requires a total compute quote.',
        }
        hint = hints.get(name, 'Leave blank if unknown.' if name in OPTIONAL else '')
        controls += f'<label for="{name}">{label}<span>{hint}</span><input type="number" id="{name}" name="{name}" min="{1 if name in INTEGERS else 0}" step="{step}"' + (f' max="{maximum}"' if maximum else '') + ('' if name in OPTIONAL else ' required') + f' value="{esc(values[name])}"></label>'
    controls += '<label class="vendor-input" for="vendor_csv">Optional vendor CSV comparison<span>Up to eight options and 512 cameras · complete new recorder and disk packages · continuous retention only</span><textarea id="vendor_csv" name="vendor_csv" rows="8" maxlength="8192" spellcheck="false" placeholder="' + ','.join(COLUMNS) + '">' + esc(values.get('vendor_csv', '')) + '</textarea></label>'
    sample = Path(__file__).resolve().parents[1] / 'docs' / 'india-retail-sample.csv'
    if sample.is_file():
        controls += ('<div class="vendor-input"><button type="button" id="retail-example" data-csv="'
                     + esc(sample.read_text(encoding='utf-8')) + '">Load India example</button>'
                     '<p class="note">4 and 8 channels · WD Purple 2 or 4 TB · 20 Dec 2026. '
                     'Clear the CSV field to load the example. Confirm prices and compatibility before quoting.</p></div>')
    output = ''
    if error:
        output = '<section class="error" role="alert"><h2>Check the assumptions</h2><p>' + esc(error) + '</p></section>'
    elif result:
        money = lambda v: f'₹{v:,.0f}'
        rows = [('Total site compute', money(result['compute_inr'])), ('Additional storage allowance', money(result['storage_inr'])), ('Other supplied costs', money(result['fixed_overhead_inr']))]
        capacities = [('Edge required', result['edge_capacity_tb']), ('Additional edge capacity', result['additional_edge_capacity_tb'])]
        if result['reuse_nvr']:
            capacities += [('NVR required', result['nvr_capacity_tb']), ('Additional NVR capacity', result['additional_nvr_capacity_tb'])]
        metrics = [
            ('Cameras at this site', f"{result['cameras']:,}"),
            ('Edge nodes', f"{result['node_count']:,}"),
            ('Hosts × cameras on each host', result['node_layout']),
            ('Most cameras on one node', f"{result['max_node_cameras']:,}"),
            ('Average recording ingress', f"{result['recording_mbps']:,.2f} Mbps"),
            ('Peak recording ingress', f"{result['peak_recording_mbps']:,.2f} Mbps"),
        ]
        recorder_metrics = [
            ('Largest recorder channel rating' if values['recorder_channels'] == '' else 'Channels per recorder', f"{result['recorder_channels']:,}"),
            ('Recorder units', f"{result['recorder_units']:,}"),
            ('Usable channels on largest unit' if values['recorder_channels'] == '' else 'Usable cameras per recorder', f"{result['usable_channels_per_recorder']:,}"),
            ('Spare usable channels', f"{result['spare_channels']:,}"),
        ]
        definition = lambda entries: '<dl>' + ''.join('<div><dt>' + esc(label) + '</dt><dd>' + esc(value) + '</dd></div>' for label, value in entries) + '</dl>'
        recorder_heading = 'Required recorder layout' if result['reuse_nvr'] else 'Recorder comparison'
        recorder_note = ('Recorder units cover the whole site, including existing units. Confirm which hardware is already owned.'
                         if result['reuse_nvr'] else 'Edge recording is selected. These recorder units are a comparison and are optional.')
        output = (
            '<section class="result" id="result"><p class="eyebrow">Indicative quotation · '
            + datetime.now().strftime('%d %b %Y') + '</p><h2>'
            + esc(values['site_name'] or 'Installation estimate') + '</h2><p class="total">'
            + money(result['estimated_total_inr']) + '</p><p>Hardware and storage estimate. Confirm supplier prices and site acceptance before issuing a sale quotation.</p>'
            + '<h3>Site layout</h3>' + definition(metrics)
            + '<p class="note">' + ('Peak bitrate is user supplied.' if values['peak_mbps'] else 'Peak bitrate defaults to the average. Measure busy scenes before specifying ingress capacity.') + '</p>'
            + '<h3>' + recorder_heading + '</h3><p>' + esc(result['recorder_layout']) + '</p>'
            + '<p class="note">Layout shows recorder units × rated channels.</p>'
            + definition(recorder_metrics) + '<p class="note">' + recorder_note
            + ' Recorder purchase prices are excluded unless included in your supplied other costs.</p>'
            + '<h3>Storage capacity</h3><div class="capacity">'
            + ''.join('<div><strong>' + f'{amount:,.3f} TB' + '</strong><span>' + label + '</span></div>' for label, amount in capacities)
            + '</div><h3>Compute and cost</h3><p class="hardware">' + esc(result['compute_candidate'])
            + '</p><p>Compute price source — ' + esc(result['compute_price_source']) + '</p>'
            + definition(rows) + '<h3>Assumptions to verify</h3><ul>'
            + ''.join('<li>' + esc(warning) + '</li>' for warning in result['warnings']) + '</ul>'
            + lab_comparison(values, field=field) + comparison_html(comparison, comparison_error) + '</section>'
        )
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CCTV Edge · Site estimate</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f5f1;color:#172823;font:16px/1.5 system-ui,sans-serif}main{max-width:1080px;margin:auto;padding:32px 20px 64px}h1{font-size:clamp(2rem,6vw,3.2rem);line-height:1.1;margin:12px 0}h2{line-height:1.2}p{max-width:72ch}.eyebrow{font-size:.78rem;text-transform:uppercase;letter-spacing:.12em;color:#3e6655}.intro{color:#52635c}.layout{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}form,.result,.error{min-width:0;overflow-wrap:anywhere;padding:24px;border:1px solid #ced8cf;border-radius:16px;background:white}form{display:grid;grid-template-columns:1fr 1fr;gap:18px}label{display:block;font-size:.85rem;font-weight:600;min-width:0}label span{display:block;font-size:.75rem;font-weight:400;color:#52635c;min-height:1.2em}input,select,textarea{display:block;width:100%;margin-top:6px;padding:11px;border:1px solid #97ab9e;border-radius:6px;font:inherit;color:inherit;background:white}.vendor-input{grid-column:1/-1}textarea{resize:vertical;font-size:.8rem;min-width:0}.vendor-card{border-top:1px solid #ced8cf;padding:12px 0}.vendor-card h4{margin:4px 0}.vendor-result{margin-top:24px}.vendor-card details{overflow-wrap:anywhere}.check{grid-column:1/-1;display:flex;gap:10px;align-items:center}.check input{width:20px;margin:0}button{background:#1e513c;border:0;border-radius:8px;color:white;padding:13px 20px;font:inherit;font-weight:600;cursor:pointer}.actions{grid-column:1/-1}.print{background:white;color:#1e513c;border:1px solid #1e513c;margin:0 0 20px}.total{font-size:clamp(1.6rem,6vw,2.7rem);overflow-wrap:anywhere;font-weight:700;letter-spacing:-.04em;margin:12px 0}.capacity{display:grid;grid-template-columns:1fr 1fr;gap:12px;padding:16px 0}.capacity strong,.capacity span{display:block}.capacity strong{font-size:1.3rem}.capacity span{font-size:.8rem}.hardware{background:#edf5ef;padding:12px;border-radius:6px}dl div{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;border-bottom:1px solid #ddd;padding:8px 0}dd{margin:0;font-weight:600;text-align:right;overflow-wrap:anywhere}h3{margin:24px 0 8px;break-after:avoid}dt{min-width:0}li{margin:8px 0;font-size:.85rem}button:disabled{opacity:.5;cursor:default}.error{border-color:#ba4f37;color:#862d1b}.note{font-size:.85rem;color:#52635c}a{color:#1e513c}input:focus,select:focus,button:focus{outline:3px solid #e2b74c;outline-offset:2px}@media(max-width:760px){.layout{grid-template-columns:1fr}main{padding:20px 12px}form,.result,.error{min-width:0;overflow-wrap:anywhere;padding:18px}form{gap:14px}}@media(max-width:380px){form{grid-template-columns:1fr}}@media print{@page{margin:14mm}body{background:white;font-size:10pt}main{padding:0;max-width:none}.layout{display:block}form{grid-template-columns:repeat(3,1fr);gap:8px;padding:12px;margin-bottom:16px}input,select{padding:3px;border-color:#aaa}label{font-size:8pt}label span{font-size:7pt}.actions,.print,.intro,#updated,.vendor-input{display:none}.vendor-card details{display:block}.vendor-card details::details-content{content-visibility:visible;height:auto}.vendor-card{break-inside:auto}h1{font-size:22pt}.result{border:0;padding:0}h2{font-size:18pt}.total{font-size:28pt}.capacity div,li,dl div,label{break-inside:avoid}.result{break-inside:auto}h3{break-after:avoid}li{font-size:9pt}a{color:inherit}}
.result{min-width:0}.lab{contain:inline-size;margin-top:20px;min-width:0;max-width:100%;overflow-wrap:anywhere}.lab summary{cursor:pointer;font-weight:700}.lab-scroll{overflow:auto;max-width:100%;max-height:32em}.lab table{width:100%;border-collapse:collapse;font-size:.85rem}.lab th,.lab td{padding:8px;text-align:right;border-bottom:1px solid #d4ddd8;white-space:nowrap}.lab th{position:sticky;top:0;background:#e5efe9;color:#17372c}.lab td:first-child,.lab th:first-child{text-align:left}.lab caption{text-align:left;padding:8px 0}.lab tbody tr:hover{background:#ecf4ef}@media print{.lab{display:none}}
.mixed-package{border:1px solid currentColor;border-radius:12px;padding:0 16px;margin:16px 0;overflow-wrap:anywhere;break-inside:avoid}.mixed-package li{margin-bottom:10px}</style></head><body><main><p class="eyebrow">CCTV Edge · Installer tools</p><h1>Plan a camera site</h1><p class="intro">Plan any camera count, from a small shop to a site with multiple edge nodes. Compare recorder limits independently. Enter measured bitrates and current supplier costs. All storage uses decimal TB.</p><button class="print" type="button" onclick="window.print()">Print / Save PDF</button><p id="updated" class="note" aria-live="polite">Calculate after editing before saving this estimate.</p><div class="layout"><form method="post" action="/">''' + controls + '<div class="actions"><button type="submit">Calculate estimate</button><p class="note">NVR reuse keeps continuous footage on the recorder. Event retention budgets clips on the edge machine. The same plan_site calculator powers this form.</p></div></form><div>' + output + '''</div></div><p class="note">This local tool estimates capacity and cost. Compute tiers require tests with the exact cameras, simultaneous activity and retention policy. Real-device playback, power recovery and production capacity remain site acceptance checks. The pilot uses synthetic video evidence where cameras are unavailable.</p></main><script>
window.addEventListener('beforeprint', () => {
  document.querySelectorAll('.vendor-card details').forEach(details => { details.open = true; });
});
const form = document.querySelector('form');
const example = document.querySelector('#retail-example');
const csvField = document.querySelector('#vendor_csv');
if (example) {
  function protectQuote() { example.disabled = csvField.value.trim() !== ''; }
  protectQuote();
  csvField.addEventListener('input', protectQuote);
  example.addEventListener('click', () => {
    if (csvField.value.trim()) return;
    csvField.value = example.dataset.csv;
    csvField.dispatchEvent(new Event('input', {bubbles: true}));
    csvField.focus();
  });
}
const printButton = document.querySelector('.print');
if (!document.querySelector('#result')) printButton.disabled = true;
form.addEventListener('input', () => {
  printButton.disabled = true;
  document.querySelector('#updated').textContent = 'Inputs changed. Calculate the estimate before printing.';
  const result = document.querySelector('#result');
  if (result) result.hidden = true;
});
</script></body></html>'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, code, content):
        data = content.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def valid_request(self):
        expected = f'127.0.0.1:{self.server.server_port}'
        return self.headers.get('Host') == expected and self.headers.get('Origin', 'http://' + expected) == 'http://' + expected

    def do_GET(self):
        if not self.valid_request():
            return self.respond(403, 'Use the loopback URL printed by this tool.')
        if self.path != '/':
            return self.respond(404, 'Page unavailable.')
        return self.respond(200, render(result=calculate(DEFAULTS), field=getattr(self.server, 'field', None)))

    def do_POST(self):
        if not self.valid_request():
            return self.respond(403, 'Use the loopback URL printed by this tool.')
        if self.path != '/':
            return self.respond(404, 'Page unavailable.')
        values = DEFAULTS
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 65536 or self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                raise ValueError('Invalid form submission.')
            self.connection.settimeout(5)
            values = values_from_form(self.rfile.read(length).decode('utf-8', errors='strict'))
            result = calculate(values)
        except (ValueError, OverflowError, OSError) as error:
            return self.respond(400, render(values, error=str(error)))
        comparison, comparison_error = None, None
        try:
            comparison = compare_paste(values)
        except (ValueError, OverflowError, csv.Error, InvalidOperation) as error:
            comparison_error = str(error)
        self.respond(200, render(values, result, comparison=comparison, comparison_error=comparison_error, field=getattr(self.server, 'field', None)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--detector-report', type=Path, help='Local camera-export JSON from the test appliance')
    parser.add_argument('--machine', help='Label for imported measurements, e.g. N150 16GB')
    args = parser.parse_args()
    if (args.machine is None) != (args.detector_report is None):
        parser.error('Use --detector-report and --machine together.')
    try:
        field = field_report(args.detector_report, args.machine) if args.detector_report else None
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not 0 <= args.port <= 65535:
        parser.error('Port must be between 0 and 65535.')
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        server.field = field
        print(f'Open http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
