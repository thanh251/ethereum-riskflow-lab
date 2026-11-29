from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from riskflow.abm import SimulationConfig
from riskflow.experiments import analyze_snapshot, detector_scores, run_experiment
from riskflow.models import Transfer
from riskflow.storage import read_json, write_transfers


class ExperimentTests(unittest.TestCase):
    def test_experiment_split_snapshot_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            cfg = SimulationConfig(agents=30, steps=8)
            with self.assertRaisesRegex(ValueError, "disjoint"):
                run_experiment(out, [1], [1], [0], cfg)
            for invalid in (([], [2], [0]), ([1, 1], [2], [0]), ([1], [2], [float("nan")])):
                with self.assertRaises(ValueError):
                    run_experiment(out, *invalid, cfg)
            report = run_experiment(out, [1], [2], [0, 1], cfg)
            folder = sorted(p for p in out.iterdir() if p.is_dir())[0]
            snapshot = analyze_snapshot(folder / "transfers.csv", folder / "manifest.json")
            self.assertEqual(snapshot["result"], read_json(folder / "result.json")["result"])
            again = run_experiment(Path(tmp) / "again", [1], [2], [0, 1], cfg)
            self.assertEqual(report, again)
            # Evaluation seeds change neither the search nor the selected thresholds.
            run_experiment(Path(tmp) / "other", [1], [99], [0, 1], cfg)
            first = read_json(out / "configuration.json")
            other = read_json(Path(tmp) / "other/configuration.json")
            self.assertEqual(first["selected_thresholds"], other["selected_thresholds"])
            self.assertEqual(first["calibration_search"], other["calibration_search"])
            for row in report["runs"]:
                for result in row["result"]["detectors"].values():
                    self.assertEqual(sum(result[k] for k in ("tp", "fp", "fn", "tn")), row["result"]["observed_wallets"])
            with (folder / "transfers.csv").open("a") as handle:
                handle.write("\n")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                analyze_snapshot(folder / "transfers.csv", folder / "manifest.json")

    def test_mainnet_csv_without_labels_or_rpc(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv = Path(tmp) / "mainnet.csv"
            write_transfers(csv, [Transfer("a", 0, 1, 1, "a", "b", 200)])
            with patch("riskflow.rpc.EthereumRpc.call", side_effect=AssertionError("RPC forbidden")):
                result = analyze_snapshot(csv)
            self.assertNotIn("detectors", result["result"])
            self.assertEqual(result["result"]["dataset"]["transfer_count"], 1)
            write_transfers(csv, [Transfer("a", 0, 1, 1, "a", "b", float("nan"))])
            with self.assertRaisesRegex(ValueError, "finite"):
                analyze_snapshot(csv)

    def test_baselines_use_same_observed_wallets(self):
        transfers = [Transfer(str(i), 0, i, i, "hub", str(i), 100 + i) for i in range(5)]
        graph, scores = detector_scores(transfers)
        for model in scores.values():
            self.assertEqual(set(model), set(graph.nodes))
        self.assertEqual(scores["amount"]["hub"], 104)
        self.assertEqual(scores["fan"]["hub"], 5)


if __name__ == "__main__":
    unittest.main()
