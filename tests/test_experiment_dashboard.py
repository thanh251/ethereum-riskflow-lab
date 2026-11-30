import json
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from riskflow.experiment_store import ExperimentBusy, ExperimentStore
from riskflow.server import DashboardHandler
from riskflow.storage import read_json
from riskflow.abm import SimulationConfig
from riskflow.config import Settings
from riskflow.pipeline import run_abm


PAYLOAD = {"agents": 30, "steps": 8, "calibration_seeds": [101],
           "evaluation_seeds": [201, 202], "intensities": [0, 1]}


class QuietHandler(DashboardHandler):
    def log_message(self, *args):
        pass


class ExperimentDashboardTests(unittest.TestCase):
    def test_demo_clears_stale_mainnet_source_and_experiment_preserves_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            processed, raw = root / 'processed', root / 'raw'
            processed.mkdir()
            (processed / 'source.json').write_text('{"from_block": 1, "to_block": 2}')
            with patch('riskflow.pipeline.PROCESSED_DIR', processed), patch('riskflow.pipeline.RAW_DIR', raw):
                run_abm(SimulationConfig(agents=30, steps=8), Settings(mainnet_rpc_url='unused'))
            self.assertIsNone(read_json(processed / 'source.json'))
            before = {file.name: file.read_bytes() for file in processed.iterdir()}
            ExperimentStore(root / 'experiments').create(PAYLOAD)
            self.assertEqual(before, {file.name: file.read_bytes() for file in processed.iterdir()})

    def test_validation_rejects_invalid_and_oversized_requests(self):
        for change in ({"calibration_seeds": [201]}, {"evaluation_seeds": [201, 201]},
                       {"calibration_seeds": [True]}, {"intensities": [float("nan")]},
                       {"intensities": [0, 0]}, {"intensities": [2]}, {"agents": 1},
                       {"agents": 1001}, {"steps": 201}, {"steps": 1.5},
                       {"calibration_seeds": list(range(21))}, {"output": "/tmp/unwanted"},
                       {"calibration_seeds": [2**60]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ExperimentStore.validate({**PAYLOAD, **change})
        for payload in (None, [], "config"):
            with self.assertRaises(ValueError):
                ExperimentStore.validate(payload)

    def test_history_persists_and_selected_run_matches_its_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ExperimentStore(Path(tmp) / "experiments")
            first = store.create(PAYLOAD)
            second = store.create({**PAYLOAD, "evaluation_seeds": [301]})
            restored = ExperimentStore(store.root)
            self.assertEqual([row["id"] for row in restored.history()], [second["id"], first["id"]])
            self.assertEqual(restored.load(first["id"]), first)
            self.assertEqual(len(first["report"]["runs"]), 6)
            for index, expected in enumerate(first["report"]["runs"]):
                detail = restored.run(first["id"], index)
                self.assertEqual(detail["row"], expected)
                self.assertEqual(detail["graph"]["meta"]["node_count"], expected["result"]["observed_wallets"])
                self.assertEqual(detail["metrics"]["detection"], expected["result"]["detectors"]["rules"])
                self.assertEqual(detail["metrics"]["transfer_count"], expected["result"]["dataset"]["transfer_count"])
            with self.assertRaises(FileNotFoundError):
                restored.run(first["id"], -1)
            with self.assertRaises(FileNotFoundError):
                restored.run(first["id"], 99)
            with self.assertRaises(FileNotFoundError):
                restored.load("../../.env")
            (store.root / ("a" * 32)).mkdir()  # Incomplete output is excluded.
            self.assertEqual(len(restored.history()), 2)
            configuration = read_json(store.root / first["id"] / "configuration.json")
            self.assertEqual(configuration["evaluation_seeds"], [201, 202])
            csv = next((store.root / first["id"]).glob('000-*/transfers.csv'))
            with csv.open('a') as handle:
                handle.write('\n')
            with self.assertRaisesRegex(ValueError, 'checksum'):
                restored.run(first["id"], 0)

    def test_busy_experiment_does_not_create_another_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ExperimentStore(Path(tmp) / "experiments")
            with store.lock, self.assertRaises(ExperimentBusy):
                store.create(PAYLOAD)
            self.assertFalse(store.root.exists())

    def test_http_create_history_detail_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
            server.experiments = ExperimentStore(Path(tmp) / "experiments")
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            base = f"http://127.0.0.1:{server.server_port}"
            def request(route, payload=None, origin=None):
                headers = {"Content-Type": "application/json"}
                if origin:
                    headers["Origin"] = origin
                req = Request(base + route, data=json.dumps(payload).encode() if payload is not None else None,
                              headers=headers)
                try:
                    with urlopen(req, timeout=10) as response:
                        return response.status, json.loads(response.read())
                except HTTPError as error:
                    return error.code, json.loads(error.read())
            try:
                req = Request(base + '/app.js', headers={'If-Modified-Since': 'Thu, 01 Jan 2099 00:00:00 GMT'})
                with urlopen(req, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers['Cache-Control'], 'no-store')
                    self.assertIn(b'datasetRequest', response.read())
                self.assertEqual(request('/api/experiments'), (200, []))
                self.assertEqual(request('/api/experiments', PAYLOAD, 'https://other.example')[0], 403)
                self.assertEqual(request('/api/experiments', {**PAYLOAD, 'agents': 0})[0], 400)
                status, experiment = request('/api/experiments', PAYLOAD, base)
                self.assertEqual(status, 201)
                identifier = experiment['id']
                self.assertEqual(request('/api/experiments')[1][0]['id'], identifier)
                self.assertEqual(request('/api/experiments/' + identifier)[1], experiment)
                status, detail = request(f'/api/experiments/{identifier}/runs/2')
                self.assertEqual(status, 200)
                self.assertEqual(detail['row']['split'], 'evaluation')
                self.assertEqual(request(f'/api/experiments/{identifier}/runs/999')[0], 404)
                self.assertEqual(request('/api/experiments/invalid')[0], 404)
                with server.experiments.lock:
                    self.assertEqual(request('/api/experiments', PAYLOAD)[0], 409)
            finally:
                server.shutdown()
                worker.join(timeout=5)
                server.server_close()


if __name__ == '__main__':
    unittest.main()
