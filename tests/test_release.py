from pathlib import Path
import tomllib
import unittest

from scripts.scan_history import matches
from src.aethel import __version__


class Release(unittest.TestCase):
    def test_consistent_version(self):
        root = Path(__file__).resolve().parents[1]
        spec = tomllib.loads((root / "pyproject.toml").read_text("utf8"))
        lock = tomllib.loads((root / "uv.lock").read_text("utf8"))
        self.assertEqual(spec["project"]["version"], __version__)
        packages = [p["version"] for p in lock["package"] if p["name"] == spec["project"]["name"]]
        self.assertEqual(packages, [__version__])

    def test_synthetic_patterns(self):
        samples = {"private-key": b"-----BEGIN PRIVATE KEY-----\n" + b"A" * 45,
                   "bearer": b"Authorization: Bearer " + b"a" * 28,
                   "assignment": b"CLIENT_SECRET=" + b"b" * 21,
                   "jwt": b"eyJ" + b"x" * 21 + b"." + b"y" * 22 + b"." + b"z" * 17,
                   "service-token": b"ghp_" + b"C" * 36,
                   "url-password": b"https://example:" + b"x" * 9 + b"@example.invalid"}
        for rule, data in samples.items():
            with self.subTest(rule=rule):
                self.assertIn(rule, matches(data))
        self.assertEqual(matches(b"set TOKEN in the environment"), [])
