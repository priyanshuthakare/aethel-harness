"""Trusted deterministic scorer. Only the coordinator may import this file."""

import json

from hermit.task import JudgeResult

KEYS = {"total_cents", "posted_count"}


def _unique(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("Duplicate keys")
    return values


def score(task, output):
    posted = [cents for status, cents in task["rows"] if status == "posted"]
    correct = False
    raw = output.output
    if isinstance(raw, str) and len(raw) <= 512:
        try:
            data = json.loads(raw, object_pairs_hook=_unique)
            correct = (
                isinstance(data, dict) and data.keys() == KEYS
                and all(type(value) is int for value in data.values())
                and data == {"total_cents": sum(posted), "posted_count": len(posted)}
            )
        except (ValueError, RecursionError):
            pass
    return JudgeResult(score=float(correct), feedback="")
