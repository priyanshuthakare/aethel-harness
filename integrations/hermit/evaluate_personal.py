"""Evaluate existing result files on the trusted host. This command starts no sessions."""
import argparse
import json
from pathlib import Path

from integrations.hermit.phase2_judge import measure
from src.aethel.experiment_plan import BENCHMARK


def evaluate(expected, results):
    if not isinstance(results, dict) or not results.keys() <= expected.keys():
        raise ValueError("Results must be an object keyed by task IDs from the selected split")
    return {key: measure(results.get(key), answer) for key, answer in expected.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", "validation", "test"), required=True)
    parser.add_argument("--baseline", type=Path, required=True, help="JSON object mapping task IDs to raw reply strings")
    parser.add_argument("--candidate", type=Path, help="Same schema and execution settings as baseline")
    args = parser.parse_args()
    expected = json.loads((BENCHMARK / "private" / f"{args.split}.json").read_text(encoding="utf-8"))
    baseline = evaluate(expected, json.loads(args.baseline.read_text(encoding="utf-8")))
    report = {"split": args.split, "baseline": baseline}
    if args.candidate:
        candidate = evaluate(expected, json.loads(args.candidate.read_text(encoding="utf-8")))
        report["candidate"] = candidate
        report["correctness_delta"] = {task: score["correctness"] - baseline[task]["correctness"]
                                       for task, score in candidate.items()}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

