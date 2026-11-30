"""Offline simulation evaluation; calibration and evaluation seeds never overlap."""
from __future__ import annotations

from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
import math
from pathlib import Path
import platform
from statistics import mean, pstdev
import subprocess

from .abm import SimulationConfig, labels_from_transfers, risk_ground_truth, simulate
from .graph import build_graph
from .metrics import behavior_detection, classification_metrics, dataset_metrics
from .risk import RiskThresholds, score_node
from .storage import file_sha256, read_json, read_transfers, write_json, write_transfers


CANDIDATES = {
    "amount": (100, 200, 300, 450, 600),
    "fan": (3, 5, 7, 9),
    "rules": (20, 40, 60, 70, 90),
}
METRICS = ("precision", "recall", "f1", "false_positive_rate")


def code_version() -> dict:
    package = Path(__file__).resolve().parent
    root = package.parent.parent
    source_checkout = package.parent.name == "src" and (root / "pyproject.toml").is_file()
    revision, dirty = "unknown", None
    if source_checkout:
        try:
            commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
            status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True)
        except OSError:
            pass  # Git metadata is optional, including for downloaded source archives.
        else:
            if commit.returncode == 0:
                revision = commit.stdout.strip() or "unknown"
            if status.returncode == 0:
                dirty = bool(status.stdout)
    # Hash the actual package in both src/ and site-packages installations.
    # Canonical names preserve existing checkout hashes; scripts ship only in source.
    sources = [(f"src/riskflow/{path.relative_to(package).as_posix()}", path)
               for path in package.rglob("*.py")]
    if source_checkout:
        sources.extend((f"scripts/{path.name}", path) for path in (root / "scripts").glob("*.py"))
    digest = sha256()
    for name, path in sorted(sources):
        digest.update(name.encode())
        digest.update(path.read_bytes())
    return {"revision": revision, "dirty": dirty,
            "python_source_sha256": digest.hexdigest(), "python": platform.python_version()}


def detector_scores(transfers, seed_addresses=(), fast_window_seconds=900, rule_thresholds=None):
    graph = build_graph(transfers, seed_addresses, fast_window_seconds)
    amount = {address: 0.0 for address in graph.nodes}
    for tx in graph.transfers:
        for address in (tx.from_address, tx.to_address):
            if address in amount:
                amount[address] = max(amount[address], tx.amount)
    scores = {
        "amount": amount,  # Largest incident transfer, not total turnover.
        "fan": {a: max(len(n.unique_senders), len(n.unique_receivers)) for a, n in graph.nodes.items()},
        "rules": {a: score_node(n, rule_thresholds).score for a, n in graph.nodes.items()},
    }
    return graph, scores


def evaluate(transfers, labels, thresholds, seed_addresses=(), fast_window_seconds=900, rule_thresholds=None):
    graph, scores = detector_scores(transfers, seed_addresses, fast_window_seconds, rule_thresholds)
    universe = set(graph.nodes)
    truth = risk_ground_truth(labels) & universe
    return {
        "dataset": dataset_metrics(transfers, len(graph.nodes), len(graph.edges)),
        "created_agents": len(labels), "observed_wallets": len(universe),
        "observed_positive_wallets": len(truth),
        "detectors": {
            name: {"threshold": thresholds[name], "by_behavior": behavior_detection(
                {a for a, value in values.items() if value >= thresholds[name]}, labels, universe),
                **classification_metrics(
                {a for a, value in values.items() if value >= thresholds[name]}, truth, universe)}
            for name, values in scores.items()
        },
    }


def select_thresholds(calibration, candidates=None):
    """Macro F1 over calibration runs; tie: lower FPR, then lower threshold."""
    grid = candidates or CANDIDATES
    selected, search = {}, {}
    for detector, values in grid.items():
        search[detector] = []
        for threshold in values:
            rows = []
            for transfers, labels in calibration:
                graph, scores = detector_scores(transfers)
                rows.append(classification_metrics(
                    {a for a, value in scores[detector].items() if value >= threshold},
                    risk_ground_truth(labels), set(graph.nodes)))
            search[detector].append({"threshold": threshold,
                                     "mean_f1": mean(row["f1"] for row in rows),
                                     "mean_fpr": mean(row["false_positive_rate"] for row in rows)})
        winner = max(search[detector], key=lambda row: (row["mean_f1"], -row["mean_fpr"], -row["threshold"]))
        selected[detector] = winner["threshold"]
    return selected, search


def summarize(rows):
    result = {}
    for split in ("calibration", "evaluation"):
        for intensity in sorted({row["config"]["adaptive_intensity"] for row in rows}):
            group = [row for row in rows if row["split"] == split and row["config"]["adaptive_intensity"] == intensity]
            result[f"{split}/intensity={intensity}"] = {
                detector: {metric: {
                    "mean": mean(values), "std_population": pstdev(values),
                    "min": min(values), "max": max(values), "runs": len(values),
                } for metric in METRICS
                    for values in [[row["result"]["detectors"][detector][metric] for row in group]]}
                for detector in CANDIDATES
            }
    return result


def run_experiment(output: Path, calibration_seeds, evaluation_seeds, intensities, base: SimulationConfig):
    calibration_seeds, evaluation_seeds, intensities = list(calibration_seeds), list(evaluation_seeds), list(intensities)
    if not calibration_seeds or not evaluation_seeds or not intensities:
        raise ValueError("Both seed splits and intensities must be nonempty")
    if set(calibration_seeds) & set(evaluation_seeds):
        raise ValueError("Calibration and evaluation seeds must be disjoint")
    for values in (calibration_seeds, evaluation_seeds, intensities):
        if len(set(values)) != len(values):
            raise ValueError("Duplicate seeds or intensities are not allowed")
    configs = [(split, replace(base, seed=seed, adaptive_intensity=intensity))
               for split, seeds in (("calibration", calibration_seeds), ("evaluation", evaluation_seeds))
               for seed in seeds for intensity in intensities]
    # Select thresholds without generating or inspecting any evaluation data.
    calibration = [simulate(cfg) for split, cfg in configs if split == "calibration"]
    thresholds, search = select_thresholds(calibration)
    output.mkdir(parents=True, exist_ok=False)
    provenance = code_version()
    write_json(output / "configuration.json", {
        "base_config": asdict(base), "calibration_seeds": calibration_seeds,
        "evaluation_seeds": evaluation_seeds, "intensities": intensities,
        "threshold_candidates": CANDIDATES, "selected_thresholds": thresholds,
        "selection": "macro F1; tie: lower FPR, then lower threshold; calibration only",
        "calibration_search": search, "rule_thresholds": asdict(RiskThresholds()),
        "fast_window_seconds": 900, "seed_addresses": [], "code": provenance,
        "interpretation": "Synthetic scenario labels only; not illegal-activity detection on Mainnet",
    })
    rows, calibration_index = [], 0
    for index, (split, cfg) in enumerate(configs):
        if split == "calibration":
            transfers, labels = calibration[calibration_index]
            calibration_index += 1
        else:
            transfers, labels = simulate(cfg)
        folder = output / f"{index:03d}-{split}-seed-{cfg.seed}-a-{cfg.adaptive_intensity}"
        folder.mkdir()
        csv_path = folder / "transfers.csv"
        write_transfers(csv_path, transfers)
        manifest = {"schema_version": 2, "source": "abm", "config": asdict(cfg), "labels": labels,
                    "csv": csv_path.name, "sha256": file_sha256(csv_path), "thresholds": thresholds,
                    "rule_thresholds": asdict(RiskThresholds()), "fast_window_seconds": 900,
                    "seed_addresses": [], "code": provenance}
        write_json(folder / "manifest.json", manifest)
        result = evaluate(transfers, labels, thresholds)
        row = {"split": split, "config": asdict(cfg), "sha256": manifest["sha256"], "result": result}
        write_json(folder / "result.json", row)
        rows.append(row)
    report = {"runs": rows, "summary": summarize(rows)}
    write_json(output / "report.json", report)
    write_json(output / "metadata.json", {"created_at": datetime.now(timezone.utc).isoformat()})
    return report


def analyze_snapshot(csv_path: Path, manifest_path: Path | None = None):
    """Read a local snapshot only. Never contact an RPC or overwrite demo artifacts."""
    manifest = read_json(manifest_path) if manifest_path else {}
    checksum = file_sha256(csv_path)
    if manifest.get("sha256") and manifest["sha256"] != checksum:
        raise ValueError("Snapshot SHA-256 does not match manifest")
    transfers = read_transfers(csv_path)
    if any(not math.isfinite(tx.amount) or tx.amount <= 0 for tx in transfers):
        raise ValueError("Snapshot amounts must be finite and positive")
    seeds = manifest.get("seed_addresses", [])
    window = manifest.get("fast_window_seconds", 900)
    rules = RiskThresholds(**manifest.get("rule_thresholds", {}))
    graph, _ = detector_scores(transfers, seeds, window, rules)
    result = {"dataset": dataset_metrics(transfers, len(graph.nodes), len(graph.edges)),
              "alerts": [score_node(node, rules).to_dict() for node in graph.nodes.values()]}
    if manifest.get("source") == "abm" and manifest.get("schema_version") == 2:
        derived = labels_from_transfers(transfers, manifest.get("labels", {}))
        if manifest.get("labels") != derived:
            raise ValueError("Snapshot labels do not match successful scenario transfers")
        result = evaluate(transfers, derived, manifest["thresholds"], seeds, window, rules)
    return {"sha256": checksum, "original_code": manifest.get("code"), "analysis_code": code_version(),
            "result": result}
