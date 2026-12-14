"""Resolve local backend policy and attach bounded turns to portable sessions."""

import json
import os
import time
import tomllib
from pathlib import Path

from . import provider_cache
from .backends import BACKENDS, BLOCKERS, NativeCLI
from .codex import PROFILES, VERIFIED_DEFAULT_MODEL
from .context import is_conversational_task
from .registry import Registry
from .runtime import run
from .sessions import Sessions
from .wsl_backends import (
    WslAntigravity,
    WslOpenCode,
    backend_credential_isolated,
    backend_proof_ready,
    wsl_auth_status,
    wsl_opencode_auth,
)
from .wsl_codex import WslCodex, proof_ready


DAILY_BACKENDS = frozenset({"codex"})


def settings(state):
    path = state.root / "providers.toml"
    values = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    allowed = {"backend", "routing", "enabled", "preferences", "timeout", "model", "effort",
               "opencode_provider", "allowed_opencode_providers"}
    if values.keys() - allowed:
        raise ValueError("Unknown provider configuration field")
    config = {"backend": "codex", "routing": "manual", "enabled": ["codex"],
              "preferences": {}, "timeout": 90, "model": {}, "effort": {},
              "opencode_provider": None, "allowed_opencode_providers": [], **values}
    if config["backend"] not in BACKENDS or config["routing"] not in {"manual", "preferred", "automatic"}:
        raise ValueError("Invalid backend or routing preference")
    if not isinstance(config["enabled"], list) or not set(config["enabled"]) <= set(BACKENDS):
        raise ValueError("Invalid enabled backend list")
    if type(config["timeout"]) is not int or not 10 <= config["timeout"] <= 720:
        raise ValueError("Configured deadline must be 10 to 720 seconds")
    for key in ("preferences", "model", "effort"):
        if not isinstance(config[key], dict) or any(not isinstance(value, str) for value in config[key].values()):
            raise ValueError(f"Invalid {key} configuration")
    if any(value not in BACKENDS for value in config["preferences"].values()):
        raise ValueError("Routing preferences must name an existing backend")
    if any(set(config[key]) - set(BACKENDS) for key in ("model", "effort")):
        raise ValueError("Model and effort tables must name existing backends")
    if config["opencode_provider"] is not None and not isinstance(config["opencode_provider"], str):
        raise ValueError("Invalid opencode_provider setting")
    if not isinstance(config["allowed_opencode_providers"], list) or any(
        not isinstance(value, str) for value in config["allowed_opencode_providers"]
    ):
        raise ValueError("Invalid allowed_opencode_providers list")
    return config


def save_providers_config(state, config):
    """Persist validated non-secret backend preferences to providers.toml."""
    lines = [
        f'backend = {json.dumps(config["backend"])}',
        f'routing = {json.dumps(config["routing"])}',
        f'enabled = {json.dumps(config["enabled"])}',
        f'timeout = {int(config["timeout"])}',
    ]
    if config.get("opencode_provider"):
        lines.append(f'opencode_provider = {json.dumps(config["opencode_provider"])}')
    if config.get("allowed_opencode_providers"):
        lines.append(f'allowed_opencode_providers = {json.dumps(config["allowed_opencode_providers"])}')
    for table in ("model", "effort", "preferences"):
        values = config.get(table) or {}
        if values:
            lines.append(f"\n[{table}]")
            for key, val in sorted(values.items()):
                lines.append(f"{key} = {json.dumps(val)}")
    target = state.root / "providers.toml"
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def select_opencode_provider(state, provider_id, *, allow_metered=False):
    if provider_id == "opencode":
        billing = "free_tier"
        entry = None
    else:
        auth = NativeCLI("opencode").auth()
        wsl_auth = wsl_opencode_auth() if os.name == "nt" else auth
        host_providers = {item["provider_id"]: item for item in auth.get("providers", [])}
        wsl_providers = {item["provider_id"]: item for item in wsl_auth.get("providers", [])}
        entry = wsl_providers.get(provider_id) or host_providers.get(provider_id)
        if not entry:
            raise ValueError(f"OpenCode provider '{provider_id}' is not configured in WSL opencode auth list")
        if entry["kind"] == "api" and not allow_metered:
            raise ValueError(
                f"Provider '{provider_id}' uses metered API credentials. "
                "Pass --allow-metered explicitly to authorize it; Aethel never enables metered API billing automatically."
            )
        if os.name == "nt" and provider_id not in wsl_providers:
            raise ValueError(
                f"Provider '{provider_id}' is only authenticated on Windows host, not inside isolated WSL. "
                "Run `aethel providers connect opencode --wsl` first."
            )
        billing = entry["billing"]
    config = settings(state)
    config["opencode_provider"] = provider_id
    allowed = set(config.get("allowed_opencode_providers", []))
    allowed.add(provider_id)
    config["allowed_opencode_providers"] = sorted(allowed)
    if "opencode" not in config["enabled"]:
        config["enabled"] = [*config["enabled"], "opencode"]
    path = save_providers_config(state, config)
    provider_cache.invalidate("opencode")
    return {"opencode_provider": provider_id, "allowed_opencode_providers": config["allowed_opencode_providers"],
            "enabled": config["enabled"], "billing": billing, "config_path": str(path)}


def enable_backend(state, backend_name):
    """Persistently include an isolated/authorized backend in providers.toml without switching default."""
    if backend_name not in BACKENDS:
        raise ValueError("Unknown backend")
    config = settings(state)
    if backend_name not in config["enabled"]:
        config["enabled"] = [*config["enabled"], backend_name]
        save_providers_config(state, config)
    provider_cache.invalidate(backend_name)
    return config


def quota_group(backend, model_provider, auth):
    if model_provider == "openai" and auth == "chatgpt":
        return "chatgpt"
    if backend == "antigravity" and auth == "google":
        return "google-antigravity"
    return None


def _opencode_allowed(config):
    cfg = config or {}
    allowed = set(cfg.get("allowed_opencode_providers") or [])
    if cfg.get("opencode_provider"):
        allowed.add(cfg["opencode_provider"])
    return allowed


def _opencode_ready(config=None):
    if not backend_proof_ready("opencode"):
        return False
    allowed = _opencode_allowed(config)
    if "opencode" in allowed:
        return True
    if not allowed:
        return False
    wsl_auth = wsl_opencode_auth()
    wsl_providers = {item["provider_id"] for item in wsl_auth.get("providers", [])}
    return bool(allowed & wsl_providers)


def _backend_ready(name, config=None):
    if name == "codex":
        return proof_ready()
    if name == "opencode":
        return _opencode_ready(config)
    if not backend_proof_ready(name):
        return False
    if name == "antigravity":
        return wsl_auth_status("antigravity") == "signed_in" and backend_credential_isolated("antigravity")
    return False


def choose_backend(config, explicit, category):
    if explicit:
        return explicit
    preference = config["preferences"].get(category)
    mode = config["routing"]
    if mode == "preferred" and preference:
        return preference
    if mode == "automatic":
        # Unverified backends are excluded even when a local preference names them.
        for name in (preference, config["backend"], "codex"):
            if name in DAILY_BACKENDS and name in config["enabled"] and (name not in BLOCKERS or _backend_ready(name, config)):
                return name
        raise ValueError("No enabled backend has a verified execution boundary")
    return config["backend"]


def resolve_selection(config, selected, model, effort, *, profile="execution", background_discovery=True):
    """Resolve the exact manual selection for both inspection and dispatch."""
    if selected not in BACKENDS:
        raise ValueError("Unknown native agent backend")
    if selected in BLOCKERS:
        if selected == "antigravity":
            if not backend_proof_ready(selected):
                raise ValueError(BLOCKERS[selected])
            if wsl_auth_status("antigravity") != "signed_in":
                raise ValueError("Antigravity requires an isolated WSL headless login (`aethel providers connect antigravity --wsl`).")
            if not backend_credential_isolated("antigravity"):
                raise ValueError(BLOCKERS["antigravity"])
        if selected == "opencode" and not _opencode_allowed(config):
            raise ValueError("Backend 'opencode' is not ready. Chat-only OpenCode requires an authorized subscription or explicit free-tier selection (`aethel providers select-opencode`).")
    if selected not in DAILY_BACKENDS:
        raise ValueError(f"Backend '{selected}' is not ready for daily use. Only the standalone greeting "
                         "has been verified for OpenCode. Use Codex.")
    if selected not in config["enabled"]:
        raise ValueError("The selected backend is disabled in local settings")
    if selected != "antigravity" and not _backend_ready(selected, config):
        raise ValueError(BLOCKERS.get(
            selected, f"Backend '{selected}' is not ready for isolated WSL execution. Run `aethel providers doctor` to diagnose."
        ))
    if selected == "codex":
        model = model or config["model"].get(selected) or VERIFIED_DEFAULT_MODEL
        effort = effort or config["effort"].get(selected) or PROFILES[profile] or "medium"
        if model != VERIFIED_DEFAULT_MODEL or effort != "medium":
            available = NativeCLI(selected).models(detailed=True, use_cache=True)["models"]
            if not any(item["id"] == model and effort in item.get("efforts", ()) for item in available):
                raise ValueError("This model and effort combination is unavailable in native discovery")
    elif selected == "antigravity":
        model = model or config["model"].get(selected) or "gemini-4-hydrogen-medium"
        effort = effort or config["effort"].get(selected) or PROFILES[profile] or "medium"
        available = NativeCLI(selected).models(detailed=True, use_cache=True)["models"]
        if not any(item["id"] == model and effort in item.get("efforts", ()) for item in available):
            raise ValueError("This model and effort combination is unavailable in Antigravity discovery")
    else:
        allowed_oc = sorted(_opencode_allowed(config))
        model = model or config["model"].get(selected) or ("opencode/big-pickle" if "opencode" in allowed_oc else None)
        if model == "opencode/muse-ember-1.1-free":
            raise ValueError("Muse Ember is unavailable for daily chat. It only supports the standalone greeting fixture.")
        inventory = NativeCLI(selected).models(
            detailed=True, use_cache=True, allowed_opencode_providers=allowed_oc,
            cached_only=background_discovery,
        )
        if inventory.get("source") in {"missing_fresh_catalog", "catalog_invalidated"}:
            raise ValueError("OpenCode catalog is unavailable or expired. Refresh models before resubmitting.")
        available = inventory["models"]
        if not model:
            raise ValueError("Select an explicit OpenCode provider/model identifier")
        if model.split("/", 1)[0] not in allowed_oc:
            raise ValueError("Selected OpenCode provider is not authorized by current settings")
        match = next((item for item in available if item["id"] == model), None)
        if match is None:
            raise ValueError("Selected OpenCode model is unavailable in native discovery")
        if model.startswith("opencode/") and match.get("availability") != "free_catalog":
            raise ValueError("Selected OpenCode Zen model has no verified free-tier catalog entry")
        if match.get("availability") == "metered_api_unapproved":
            raise ValueError("Selected OpenCode provider requires explicit metered-API authorization")
        effort = effort or config["effort"].get(selected)
        if effort is not None and effort not in match.get("efforts", ()):
            raise ValueError("Selected OpenCode effort variant is unavailable for this model")

    return model, effort


def run_turn(state, project, task, *, backend=None, model=None, effort=None, profile="execution",
             workspace=None, session=None, timeout=None, category="general", template=None,
             skills=(), memory=True, on_event=None, quiet=False, on_run_started=None,
             submitted_at=None, persistent_codex=None, persistent_opencode=None,
             background_discovery=False, required_tools=(), expected_answer=None, require_persistent=False,
             edit_paths=None):
    t_service_start = time.monotonic()
    config = settings(state)
    selected = choose_backend(config, backend, category)
    model, effort = resolve_selection(config, selected, model, effort, profile=profile,
                                      background_discovery=background_discovery)
    if edit_paths is not None:
        from .edits import GUIDANCE, bridge, stage

        if selected != "codex" or persistent_codex is None or not require_persistent:
            raise ValueError("Edits require persistent Codex. OpenCode is chat-only.")
        if workspace is None:
            raise ValueError("Select a workspace first")
        bases = bridge(workspace, "read", paths=edit_paths)
        template = GUIDANCE + json.dumps(edit_paths)
    t_readiness_done = time.monotonic()
    timeout = config["timeout"] if timeout is None else timeout
    if not 10 <= timeout <= 720:
        raise ValueError("Use a deadline from 10 to 720 seconds for protected execution")
    sessions = Sessions(state, project)
    handoff = sessions.handoff(session) if session else None
    if handoff:
        stored = Path(handoff["workspace"])
        if workspace is not None and Path(workspace).resolve(strict=True) != stored:
            raise ValueError("Resume must use the session's recorded workspace")
        workspace = stored
    else:
        workspace = Path(workspace or Path.cwd()).resolve(strict=True)
        if not workspace.is_dir():
            raise ValueError("Choose an existing workspace directory")
        session = sessions.create(workspace, task)
    adapter, routes = Registry(state).selected(project)
    native_continuation = False
    conversational = is_conversational_task(task) and not skills and template is None
    if selected == "codex":
        if persistent_codex is not None:
            scope_sig = json.dumps(
                {"session": session, "adapter": adapter, "profile": profile, "skills": sorted(str(s) for s in skills)},
                sort_keys=True,
            )
            persistent_codex.scope(project, workspace, session, config_sig=scope_sig)
            native_continuation = persistent_codex.has_active_thread(workspace, model, effort, scope_key=scope_sig)
            provider = persistent_codex.for_turn(model, effort, on_event, strict=True) if require_persistent else (
                persistent_codex.for_turn(model, effort, on_event)
            )
        elif require_persistent:
            raise ValueError("Persistent Codex execution is required by this workflow; refusing obsolete one-shot fallback.")
        else:
            provider = WslCodex(model, effort, on_event)
    elif selected == "antigravity":
        provider = WslAntigravity(model, effort, on_event)
    else:
        allowed_oc = sorted(_opencode_allowed(config))
        if persistent_opencode is not None:
            scope_sig = json.dumps(
                {"session": session, "adapter": adapter, "profile": profile,
                 "skills": sorted(str(s) for s in skills), "allowed_providers": allowed_oc},
                sort_keys=True,
            )
            persistent_opencode.scope(project, workspace, session, config_sig=scope_sig)
            native_continuation = persistent_opencode.has_active_thread(
                workspace, model, effort, scope_key=scope_sig, workspace_free=conversational,
            )
            provider = persistent_opencode.for_turn(model, effort, on_event, allowed_providers=allowed_oc)
        elif require_persistent:
            raise ValueError("Persistent OpenCode execution is required by this workflow; refusing obsolete one-shot fallback.")
        else:
            provider = WslOpenCode(model, effort, on_event, allowed_providers=allowed_oc)
    if hasattr(provider, "workspace_free"):
        provider.workspace_free = conversational
    result = run(state, project, workspace, profile, task, timeout, adapter, routes, skills, memory,
                 provider=provider, category=category, template=template,
                 aethel_session_id=session, handoff=handoff, quiet=quiet,
                 on_run_started=on_run_started,
                 native_continuation=native_continuation, required_tools=required_tools, expected_answer=expected_answer,
                 pre_timings={
                     "submitted_at": t_service_start if submitted_at is None else submitted_at,
                     "readiness_check_ms": round((t_readiness_done - t_service_start) * 1000, 2),
                 })
    if edit_paths is not None and result["status"] == "completed":
        try:
            result["review"] = stage(state, project, workspace, result, bases)
        except (ValueError, OSError) as error:
            result["review"] = f"No patch staged. {error}"
    if result["status"] == "usage_limit":
        result["handoff_available"] = True
        result["authorized_alternatives"] = [
            name for name in config["enabled"] if name in DAILY_BACKENDS and name != selected and _backend_ready(name, config)
        ]
    return result
