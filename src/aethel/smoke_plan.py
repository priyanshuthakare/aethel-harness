"""One-start read-only verification plans for the unified runner."""

import hashlib
import json

from .backends import BLOCKERS, MODEL_ID
from .codex import VERIFIED_DEFAULT_MODEL
from .context import ROOT
from .wsl_backends import backend_credential_isolated, backend_fingerprint, backend_proof_ready
from .wsl_codex import fingerprint

TASK = (
    "Read context.py, state.py, runtime.py and sessions.py in the staged workspace. "
    "Explain in a concise Markdown report how project-scoped memory becomes context, how task results "
    "enter portable sessions, and where approval boundaries are enforced. Cite file and symbol names. "
    "Separate verified code behavior from limitations. Use read-only local inspection. "
    "Do not edit files, inspect unrelated directories or contact services."
)


def smoke_plan(backend, model=None):
    defaults = {
        "codex": VERIFIED_DEFAULT_MODEL,
        "antigravity": "gemini-4-hydrogen-medium",
        "opencode": "opencode/big-pickle",
    }
    model = model or defaults.get(backend)
    if model is not None and not MODEL_ID.fullmatch(model):
        raise ValueError("Invalid smoke-test model identifier")
    if backend == "codex" and model != VERIFIED_DEFAULT_MODEL:
        raise ValueError("The initial Codex smoke plan uses the previously verified Sol model")
    if backend == "opencode" and model and "/" not in model:
        raise ValueError("OpenCode smoke plan expects a provider/model identifier")
    workspace = ROOT / "src/aethel"
    ready = True if backend == "codex" else (backend_proof_ready(backend) and backend_credential_isolated(backend))
    manifest = {
        "purpose": "read_only_backend_smoke",
        "backend": backend,
        "model": model,
        "reasoning": "medium" if backend in ("codex", "antigravity") else None,
        "task": TASK,
        "workspace": workspace.relative_to(ROOT).as_posix(),
        "workspace_files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(workspace.glob("*.py"))},
        "acting_starts": 1,
        "editor_starts": 0,
        "deadline_seconds": 90,
        "auth": "existing_subscription_only",
        "external_writes": False,
        "memory_enabled": False,
        "learning": False,
        "promotion": False,
        "api_fallback": False,
        "sandbox_fingerprint": fingerprint() if backend == "codex" else backend_fingerprint(backend),
        "blocker": None if ready else BLOCKERS.get(backend),
    }
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(manifest, plan_sha256=digest, approval_required=True)
