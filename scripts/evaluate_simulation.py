"""Run split-seed experiments or analyze a CSV snapshot without RPC access."""
import argparse
from pathlib import Path

import _bootstrap  # noqa: F401
from riskflow.abm import SimulationConfig
from riskflow.experiments import analyze_snapshot, run_experiment
from riskflow.storage import write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--calibration-seeds", nargs="+", type=int, required=True)
    run.add_argument("--evaluation-seeds", nargs="+", type=int, required=True)
    run.add_argument("--intensities", nargs="+", type=float, required=True)
    run.add_argument("--agents", type=int, default=300)
    run.add_argument("--steps", type=int, default=24)
    run.add_argument("--start-timestamp", type=int, default=1_770_000_000)
    run.add_argument("--step-seconds", type=int, default=300)
    run.add_argument("--output", type=Path, required=True)
    snapshot = commands.add_parser("snapshot")
    snapshot.add_argument("--csv", type=Path, required=True)
    snapshot.add_argument("--manifest", type=Path)
    snapshot.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "run":
            report = run_experiment(args.output, args.calibration_seeds, args.evaluation_seeds,
                                    args.intensities, SimulationConfig(agents=args.agents, steps=args.steps,
                                    start_timestamp=args.start_timestamp, step_seconds=args.step_seconds))
            print(f"Saved {len(report['runs'])} runs to {args.output}")
        else:
            if args.output.exists():
                raise ValueError("Output already exists; choose a new output file")
            resolved = args.output.resolve()
            if resolved in {args.csv.resolve(), args.manifest.resolve() if args.manifest else None}:
                raise ValueError("Output must not overwrite snapshot inputs")
            write_json(args.output, analyze_snapshot(args.csv, args.manifest))
            print(f"Saved snapshot analysis to {args.output}")
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
