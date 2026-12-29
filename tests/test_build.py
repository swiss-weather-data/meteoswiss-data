"""Runs build.py against a small simulated MeteoSwiss server. Start with: python -m unittest"""
import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import build

build.time.sleep = lambda seconds: None
POINTS = [('805000', '2', '8050', 'Zürich'), ('805002', '2', '8050', 'Other'), ('189203', '2', '1892', 'Late'),
          ('189201', '2', '1892', 'Early'), ('805000', '1', '', 'Station with the same id')]
VALUES = {'jp2000d0': '14', 'tre200px': '9.4', 'tre200pn': '-1.5', 'rka150p0': '0.0'}


class FakeMeteoSwiss(BaseHTTPRequestHandler):
    missing = None    # (point_id, day) without a value
    days = range(27, 32)
    failures = 0
    online = '2026-12-28T07:00:00Z'  # run that is already published

    def do_GET(self):
        if FakeMeteoSwiss.failures:
            FakeMeteoSwiss.failures -= 1
            self.send_error(503)
            return
        host = f'http://127.0.0.1:{self.server.server_port}'
        if self.path == '/published.json':
            body = json.dumps({'updated': self.online})
        elif '/items' in self.path:
            def assets(run, parameters):
                return {f'vnut12.lssw.{run}.{p}.csv': {'href': f'{host}/{run}/{p}.csv'} for p in parameters}
            body = json.dumps({'features': [
                {'assets': {**assets('202612280800', VALUES), **assets('202612280900', list(VALUES)[:2])}},
                {'assets': {**assets('202612272300', VALUES), **assets('202612280900', ['tre200h0'])}},
                {'assets': {}}]})
        elif 'meta_point' in self.path:
            body = 'point_id;point_type_id;station_abbr;postal_code;point_name\r\n' + ''.join(
                f'{i};{t};;{plz};"{name}"\r\n' for i, t, plz, name in POINTS)
        else:
            run, parameter = self.path.strip('/').removesuffix('.csv').split('/')
            assert run == '202612280800', 'must use the newest complete run'
            body = f'point_id;point_type_id;Date;{parameter}\r\n'
            for i, t, _, _ in POINTS:
                for day in [f'202612{d}' for d in self.days] + ['20270101', '20270102']:
                    value = '99' if t == '1' else VALUES[parameter]
                    if (i, day) == self.missing and parameter == 'rka150p0':
                        value = ''
                    body += f'{i};{t};{day}0000;{value}\r\n'
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body.encode('latin-1'))

    def log_message(self, *args):
        pass


class BuildTest(unittest.TestCase):
    def setUp(self):
        FakeMeteoSwiss.missing, FakeMeteoSwiss.failures = None, 0
        FakeMeteoSwiss.online = '2026-12-28T07:00:00Z'
        self.server = HTTPServer(('127.0.0.1', 0), FakeMeteoSwiss)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.folder = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.folder.cleanup()

    def run_build(self, min_post_codes=2):
        out = Path(self.folder.name) / 'site'
        host = f'http://127.0.0.1:{self.server.server_port}'
        build.build(out, host, datetime(2026, 12, 28, 10), min_post_codes, f'{host}/published.json')
        return {f.name: f.read_text(encoding='utf-8') for f in out.iterdir()} if out.exists() else {}

    def test_result(self):
        files = self.run_build()
        self.assertEqual(len(files), 9000 + 1)  # 1000 to 9999 and index.html
        self.assertEqual(json.loads(files['3000.json']), {'post_code': '3000', 'forecast': []})
        data = json.loads(files['8050.json'])
        self.assertEqual((data['name'], data['updated']), ('Zürich', '2026-12-28T08:00:00Z'))
        self.assertEqual(data['forecast'][0], {'date': '2026-12-28', 'symbol': 14, 'temperature_max': 9.4,
                                               'temperature_min': -1.5, 'precipitation': 0.0})
        self.assertEqual(len(data['forecast']), 6)
        self.assertEqual(json.loads(files['1892.json'])['name'], 'Early')
        self.assertIn('2026-12-28T08:00:00Z', files['index.html'])

    def test_retries_after_server_error(self):
        FakeMeteoSwiss.failures = 2
        self.assertIn('8050.json', self.run_build())

    def test_never_replaces_a_newer_run(self):
        FakeMeteoSwiss.online = '2026-12-28T09:00:00Z'
        self.assertEqual(self.run_build(), {})
        FakeMeteoSwiss.online = '2026-12-28T08:00:00Z'
        self.assertIn('8050.json', self.run_build())

    def test_publishes_if_the_online_run_is_unknown(self):
        FakeMeteoSwiss.online = ''
        self.assertIn('8050.json', self.run_build())

    def test_stops_if_incomplete(self):
        FakeMeteoSwiss.missing = ('805000', '20261230')
        with self.assertRaises(SystemExit):
            self.run_build()


if __name__ == '__main__':
    unittest.main()
