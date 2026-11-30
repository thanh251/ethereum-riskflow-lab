from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import riskflow.experiments as experiments
from riskflow.abm import SimulationConfig
from riskflow.storage import read_json


class CodeVersionTests(unittest.TestCase):
    def test_experiment_and_snapshot_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "run"
            with patch("riskflow.experiments.subprocess.run", side_effect=FileNotFoundError("git")):
                report = experiments.run_experiment(
                    output, [1], [2], [0], SimulationConfig(agents=30, steps=8))
                folder = next(path for path in output.iterdir() if path.is_dir())
                snapshot = experiments.analyze_snapshot(folder / "transfers.csv", folder / "manifest.json")
            code = read_json(output / "configuration.json")["code"]
            self.assertEqual(code["revision"], "unknown")
            self.assertIsNone(code["dirty"])
            self.assertNotEqual(code["python_source_sha256"], sha256().hexdigest())
            self.assertEqual(len(report["runs"]), 2)
            self.assertEqual(snapshot["result"], read_json(folder / "result.json")["result"])

    def test_source_archive_with_git_but_no_repository(self):
        failure = subprocess.CompletedProcess([], 128, "", "not a git repository")
        with patch("riskflow.experiments.subprocess.run", return_value=failure):
            code = experiments.code_version()
        self.assertEqual(code["revision"], "unknown")
        self.assertIsNone(code["dirty"])
        self.assertNotEqual(code["python_source_sha256"], sha256().hexdigest())

    def test_installed_package_hash_tracks_code_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site-packages"
            package = site / "riskflow"
            shutil.copytree(Path(experiments.__file__).parent, package,
                            ignore=shutil.ignore_patterns("__pycache__"))
            command = [sys.executable, "-I", "-c",
                       "import sys,json; sys.path.insert(0,sys.argv[1]); "
                       "from riskflow.experiments import code_version; "
                       "print(json.dumps(code_version()))", str(site)]
            # No Git executable or source-tree scripts in this installation.
            env = dict(os.environ, PATH="")
            def provenance():
                return json.loads(subprocess.check_output(command, cwd=tmp, env=env, text=True))
            first = provenance()
            self.assertEqual(first["revision"], "unknown")
            self.assertIsNone(first["dirty"])
            self.assertNotEqual(first["python_source_sha256"], sha256().hexdigest())
            self.assertEqual(first, provenance())
            with (package / "risk.py").open("a") as handle:
                handle.write("\n# Changed installed implementation.\n")
            self.assertNotEqual(first["python_source_sha256"], provenance()["python_source_sha256"])


if __name__ == "__main__":
    unittest.main()
