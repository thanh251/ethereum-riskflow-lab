"""Persistent local experiment history shared by the dashboard and CLI reports."""
from __future__ import annotations

from pathlib import Path
import re
from threading import Lock
from uuid import uuid4

from .abm import SimulationConfig, labels_from_transfers
from .experiments import code_version, detector_scores, run_experiment
from .metrics import behavior_detection
from .risk import RiskThresholds, score_graph
from .storage import file_sha256, read_json, read_transfers


class ExperimentBusy(Exception):
    pass


class ExperimentStore:
    def __init__(self, root: Path):
        self.root = root
        self.lock = Lock()

    @staticmethod
    def validate(payload: dict):
        if not isinstance(payload, dict):
            raise ValueError("Cấu hình phải là một JSON object.")
        allowed = {"calibration_seeds", "evaluation_seeds", "intensities", "agents", "steps"}
        if set(payload) - allowed:
            raise ValueError("Cấu hình chứa trường không hỗ trợ.")
        calibration, evaluation = payload.get("calibration_seeds"), payload.get("evaluation_seeds")
        intensities = payload.get("intensities")
        for seeds in (calibration, evaluation):
            if not isinstance(seeds, list) or not 1 <= len(seeds) <= 20:
                raise ValueError("Mỗi tập cần từ 1 đến 20 seed.")
            if any(type(seed) is not int or abs(seed) > 2**53 - 1 for seed in seeds):
                raise ValueError("Seed phải là số nguyên an toàn.")
            if len(set(seeds)) != len(seeds):
                raise ValueError("Seed trong mỗi tập không được trùng nhau.")
        if set(calibration) & set(evaluation):
            raise ValueError("Seed chọn ngưỡng và seed đánh giá phải tách biệt.")
        if not isinstance(intensities, list) or not 1 <= len(intensities) <= 5:
            raise ValueError("Cần từ 1 đến 5 mức cường độ.")
        base = SimulationConfig(agents=payload.get("agents", 120), steps=payload.get("steps", 24))
        for value in intensities:
            SimulationConfig(adaptive_intensity=value)
        if len(set(intensities)) != len(intensities):
            raise ValueError("Các mức cường độ không được trùng nhau.")
        runs = (len(calibration) + len(evaluation)) * len(intensities)
        if base.agents > 1000 or base.steps > 200 or runs > 100 or base.agents * base.steps * runs > 2_000_000:
            raise ValueError("Lượt chạy quá lớn: tối đa 1.000 tác tử, 200 bước, 100 lượt và 2 triệu tác tử × bước × lượt. Dùng CLI cho thí nghiệm lớn hơn.")
        return calibration, evaluation, intensities, base

    def create(self, payload: dict) -> dict:
        calibration, evaluation, intensities, base = self.validate(payload)
        if not self.lock.acquire(blocking=False):
            raise ExperimentBusy("Một thí nghiệm đang chạy. Hãy chờ hoàn tất.")
        try:
            identifier = uuid4().hex
            run_experiment(self.root / identifier, calibration, evaluation, intensities, base)
            return self.load(identifier)
        finally:
            self.lock.release()

    def folder(self, identifier: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{32}", identifier):
            raise FileNotFoundError("Không tìm thấy thí nghiệm.")
        folder = self.root / identifier
        if not (folder / "metadata.json").is_file() or not (folder / "report.json").is_file():
            raise FileNotFoundError("Không tìm thấy thí nghiệm hoàn tất.")
        return folder

    def history(self) -> list[dict]:
        rows = []
        for folder in self.root.glob("*"):
            if not re.fullmatch(r"[a-f0-9]{32}", folder.name):
                continue
            try:
                self.folder(folder.name)
                config = read_json(folder / "configuration.json")
                rows.append({"id": folder.name, "created_at": read_json(folder / "metadata.json")["created_at"],
                             "config": config["base_config"], "evaluation_seeds": config["evaluation_seeds"],
                             "run_count": (len(config["calibration_seeds"]) + len(config["evaluation_seeds"])) * len(config["intensities"])})
            except (OSError, ValueError, KeyError, TypeError):
                continue  # A partial/invalid output is not a completed experiment.
        return sorted(rows, key=lambda row: row["created_at"], reverse=True)

    def load(self, identifier: str) -> dict:
        folder = self.folder(identifier)
        return {"id": identifier, "configuration": read_json(folder / "configuration.json"),
                "report": read_json(folder / "report.json"),
                "created_at": read_json(folder / "metadata.json")["created_at"]}

    def run(self, identifier: str, index: int) -> dict:
        experiment = self.load(identifier)
        if not 0 <= index < len(experiment["report"]["runs"]):
            raise FileNotFoundError("Không tìm thấy lượt mô phỏng.")
        row = experiment["report"]["runs"][index]
        cfg = row["config"]
        folder = self.folder(identifier) / f"{index:03d}-{row['split']}-seed-{cfg['seed']}-a-{cfg['adaptive_intensity']}"
        manifest = read_json(folder / "manifest.json")
        csv_path = folder / "transfers.csv"
        if file_sha256(csv_path) != manifest["sha256"]:
            raise ValueError("Dữ liệu lượt mô phỏng không khớp checksum đã lưu.")
        transfers = read_transfers(csv_path)
        labels = labels_from_transfers(transfers, manifest["labels"])
        if labels != manifest["labels"]:
            raise ValueError("Nhãn ví không khớp các giao dịch trong kịch bản.")
        graph, scores = detector_scores(transfers, manifest["seed_addresses"],
                                   manifest["fast_window_seconds"], RiskThresholds(**manifest["rule_thresholds"]))
        breakdown = {name: behavior_detection(
            {address for address, value in values.items() if value >= manifest["thresholds"][name]},
            labels, set(graph.nodes)) for name, values in scores.items()}
        return {"graph": graph.to_dict(), "alerts": [alert.to_dict() for alert in score_graph(graph.nodes.values())],
                "behavior_breakdown": breakdown, "analysis_code": code_version(),
                "metrics": {**row["result"]["dataset"], "detection": row["result"]["detectors"]["rules"]},
                "row": row}
