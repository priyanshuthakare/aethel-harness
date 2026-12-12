"""Trusted benchmark evaluator. The worker receives only the selected prompt."""
import ast
import json
from pathlib import Path


def object_pairs(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON object keys")
    return result


def same_shape(value, expected):
    if type(value) is not type(expected):
        return False
    if isinstance(expected, list):
        if not expected:
            return not value
        return all(any(same_shape(item, standard) for standard in expected) for item in value)
    if isinstance(expected, dict):
        return value.keys() == expected.keys() and all(same_shape(value[key], item) for key, item in expected.items())
    return True


def correct_field(key, value, expected):
    if key == "expression":
        try:
            return ast.dump(ast.parse(value, mode="eval")) == ast.dump(ast.parse(expected, mode="eval"))
        except (SyntaxError, ValueError, RecursionError):
            return False
    return json.dumps(value, sort_keys=True) == json.dumps(expected, sort_keys=True)


def measure(raw, expected):
    value = None
    if isinstance(raw, str) and len(raw) <= 8192:
        try:
            value = json.loads(raw, object_pairs_hook=object_pairs)
        except (ValueError, RecursionError):
            pass
    schema = same_shape(value, expected)
    present = value if type(value) is dict else {}
    passed = sum(key in present and same_shape(present[key], item)
                 and correct_field(key, present[key], item) for key, item in expected.items())
    return {"correctness": float(schema and passed == len(expected)), "schema_correct": schema,
            "constraints_met": passed, "constraints_total": len(expected),
            "fields_present": len(present.keys() & expected.keys())}


def score(task, output):
    from hermit.task import JudgeResult

    expected = json.loads(Path(__file__).with_name("expected.json").read_text(encoding="utf-8"))[task["id"]]
    return JudgeResult(score=measure(output.output, expected)["correctness"], feedback="")

