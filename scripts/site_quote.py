#!/usr/bin/env python3
"""Local CCTV quotation form backed by plan_site, without external services."""
import argparse
from dataclasses import asdict
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from plan_site import Site, plan

# Labels and form constraints only. Calculations and validation live in plan_site.
FIELDS = (
    ('bitrate_mbps', 'Average recording bitrate per camera · Mbps', '0.1', None),
    ('peak_mbps', 'Peak recording bitrate per camera · Mbps', '0.1', None),
    ('recorder_channels', 'Channels per recorder · optional limit', '1', None),
    ('recorder_mbps', 'Ingress limit per recorder · Mbps', '0.1', None),
    ('cameras_per_node', 'Maximum cameras per edge node · planning assumption', '1', None),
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
OPTIONAL = {'available_tb', 'nvr_available_tb', 'compute_inr', 'recorder_channels', 'recorder_mbps', 'peak_mbps'}
INTEGERS = {'recorder_channels', 'cameras_per_node'}
PRESETS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128)
DEFAULTS = {k: '' if v is None else str(v) for k, v in asdict(Site()).items()}
DEFAULTS['site_name'] = ''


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


def render(values=None, result=None, error=None):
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
            'compute_inr': 'Total for all edge nodes. Blank uses the planner allowance.',
            'recorder_channels': 'Independent of camera count. Blank lets the planner choose a tier.',
            'recorder_mbps': 'Requires a channel rating. Blank means bandwidth is unverified.',
            'peak_mbps': 'Measured busy-scene maximum. Blank uses the planner assumption.',
            'cameras_per_node': 'Split the site into nodes. Above 16 allocated per host requires a total compute quote.',
        }
        hint = hints.get(name, 'Leave blank if unknown.' if name in OPTIONAL else '')
        controls += f'<label for="{name}">{label}<span>{hint}</span><input type="number" id="{name}" name="{name}" min="{1 if name in INTEGERS else 0}" step="{step}"' + (f' max="{maximum}"' if maximum else '') + ('' if name in OPTIONAL else ' required') + f' value="{esc(values[name])}"></label>'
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
            + ''.join('<li>' + esc(warning) + '</li>' for warning in result['warnings']) + '</ul></section>'
        )
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CCTV Edge · Site estimate</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f5f1;color:#172823;font:16px/1.5 system-ui,sans-serif}main{max-width:1080px;margin:auto;padding:32px 20px 64px}h1{font-size:clamp(2rem,6vw,3.2rem);line-height:1.1;margin:12px 0}h2{line-height:1.2}p{max-width:72ch}.eyebrow{font-size:.78rem;text-transform:uppercase;letter-spacing:.12em;color:#3e6655}.intro{color:#52635c}.layout{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}form,.result,.error{min-width:0;overflow-wrap:anywhere;padding:24px;border:1px solid #ced8cf;border-radius:16px;background:white}form{display:grid;grid-template-columns:1fr 1fr;gap:18px}label{display:block;font-size:.85rem;font-weight:600;min-width:0}label span{display:block;font-size:.75rem;font-weight:400;color:#52635c;min-height:1.2em}input,select{display:block;width:100%;margin-top:6px;padding:11px;border:1px solid #97ab9e;border-radius:6px;font:inherit;color:inherit;background:white}.check{grid-column:1/-1;display:flex;gap:10px;align-items:center}.check input{width:20px;margin:0}button{background:#1e513c;border:0;border-radius:8px;color:white;padding:13px 20px;font:inherit;font-weight:600;cursor:pointer}.actions{grid-column:1/-1}.print{background:white;color:#1e513c;border:1px solid #1e513c;margin:0 0 20px}.total{font-size:clamp(1.6rem,6vw,2.7rem);overflow-wrap:anywhere;font-weight:700;letter-spacing:-.04em;margin:12px 0}.capacity{display:grid;grid-template-columns:1fr 1fr;gap:12px;padding:16px 0}.capacity strong,.capacity span{display:block}.capacity strong{font-size:1.3rem}.capacity span{font-size:.8rem}.hardware{background:#edf5ef;padding:12px;border-radius:6px}dl div{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;border-bottom:1px solid #ddd;padding:8px 0}dd{margin:0;font-weight:600;text-align:right;overflow-wrap:anywhere}h3{margin:24px 0 8px;break-after:avoid}dt{min-width:0}li{margin:8px 0;font-size:.85rem}button:disabled{opacity:.5;cursor:default}.error{border-color:#ba4f37;color:#862d1b}.note{font-size:.85rem;color:#52635c}a{color:#1e513c}input:focus,select:focus,button:focus{outline:3px solid #e2b74c;outline-offset:2px}@media(max-width:760px){.layout{grid-template-columns:1fr}main{padding:20px 12px}form,.result,.error{min-width:0;overflow-wrap:anywhere;padding:18px}form{gap:14px}}@media(max-width:380px){form{grid-template-columns:1fr}}@media print{@page{margin:14mm}body{background:white;font-size:10pt}main{padding:0;max-width:none}.layout{display:block}form{grid-template-columns:repeat(3,1fr);gap:8px;padding:12px;margin-bottom:16px}input,select{padding:3px;border-color:#aaa}label{font-size:8pt}label span{font-size:7pt}.actions,.print,.intro,#updated{display:none}h1{font-size:22pt}.result{border:0;padding:0}h2{font-size:18pt}.total{font-size:28pt}.capacity div,li,dl div,label{break-inside:avoid}.result{break-inside:auto}h3{break-after:avoid}li{font-size:9pt}a{color:inherit}}
</style></head><body><main><p class="eyebrow">CCTV Edge · Installer tools</p><h1>Plan a camera site</h1><p class="intro">Plan any camera count, from a small shop to a site with multiple edge nodes. Compare recorder limits independently. Enter measured bitrates and current supplier costs. All storage uses decimal TB.</p><button class="print" type="button" onclick="window.print()">Print / Save PDF</button><p id="updated" class="note" aria-live="polite">Calculate after editing before saving this estimate.</p><div class="layout"><form method="post" action="/">''' + controls + '<div class="actions"><button type="submit">Calculate estimate</button><p class="note">NVR reuse keeps continuous footage on the recorder. Event retention budgets clips on the edge machine. The same plan_site calculator powers this form.</p></div></form><div>' + output + '''</div></div><p class="note">This local tool estimates capacity and cost. Compute tiers require tests with the exact cameras, simultaneous activity and retention policy. Real-device playback, power recovery and production capacity remain site acceptance checks. The pilot uses synthetic video evidence where cameras are unavailable.</p></main><script>
const form = document.querySelector('form');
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
        return self.respond(200, render(result=calculate(DEFAULTS)))

    def do_POST(self):
        if not self.valid_request():
            return self.respond(403, 'Use the loopback URL printed by this tool.')
        if self.path != '/':
            return self.respond(404, 'Page unavailable.')
        values = DEFAULTS
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 16384 or self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                raise ValueError('Invalid form submission.')
            self.connection.settimeout(5)
            values = values_from_form(self.rfile.read(length).decode('utf-8', errors='strict'))
            result = calculate(values)
        except (ValueError, OverflowError, OSError) as error:
            return self.respond(400, render(values, error=str(error)))
        self.respond(200, render(values, result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('Port must be between 0 and 65535.')
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'Open http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
