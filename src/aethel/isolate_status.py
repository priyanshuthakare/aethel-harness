"""Read-only isolation readiness for harness gating (no live probes)."""

from __future__ import annotations

import json
from pathlib import Path

from .wsl_codex import PROOF, fingerprint


def status_for_backend(backend, proof_path=None):
    """Return JSON-serializable readiness. Never starts a provider or isolation probe."""
    if backend != "codex":
        return {
            "ok": False,
            "backend": backend,
            "fingerprint": None,
            "reason": "daily harness allows Codex only",
        }
    path = Path(proof_path) if proof_path is not None else PROOF
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {
            "ok": False,
            "backend": "codex",
            "fingerprint": None,
            "reason": f"missing or unreadable proof at {path}",
        }
    try:
        expected = fingerprint()
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "backend": "codex",
            "fingerprint": None,
            "reason": f"cannot compute fingerprint: {exc}",
        }
    actual = report.get("fingerprint")
    if report.get("status") != "verified":
        return {
            "ok": False,
            "backend": "codex",
            "fingerprint": actual if isinstance(actual, str) else None,
            "reason": "proof status is not verified",
        }
    if actual != expected:
        return {
            "ok": False,
            "backend": "codex",
            "fingerprint": actual if isinstance(actual, str) else None,
            "reason": "proof fingerprint does not match current sources",
        }
    return {
        "ok": True,
        "backend": "codex",
        "fingerprint": expected,
        "reason": "verified",
    }
