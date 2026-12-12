"""Discovery and command construction for the supported native agent CLIs."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .codex import VERIFIED_DEFAULT_MODEL, binary, environment
from .context import ROOT
from .credential_check import LINUX_ANTIGRAVITY, LINUX_CODEX
from . import provider_cache

BACKENDS = ("codex", "antigravity", "opencode")
_VERSION_CACHE = {}
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}")
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
AGY_EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")
AGY_MODEL_DEFAULT_EFFORT = {
    "gemini-4-hydrogen-low": "low",
    "gemini-4-hydrogen-medium": "medium",
    "gemini-4-hydrogen-high": "high",
    "gemini-4-hydrogen-xhigh": "xhigh",
}
OPENCODE_PROVIDER_IDS = {
    "nvidia": "nvidia",
    "agentrouter": "agentrouter",
    "zenmux": "zenmux",
    "moonshot ai": "moonshotai",
    "openai": "openai",
    "anthropic": "anthropic",
    "google": "google",
    "opencode": "opencode",
    "deepseek": "deepseek",
    "openrouter": "openrouter",
}
BLOCKERS = {
    "antigravity": (
        "Antigravity live execution is blocked: staged antigravity-oauth-token shares UID with agy inside "
        "cli_home and same-UID direct/shell read isolation is unverified (discovery-only)."
    ),
    "opencode": "OpenCode requires an explicitly authorized underlying provider and a verified outer sandbox that protects its native credential store.",
}


def command_output(command, *, timeout=18, cwd=None):
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, cwd=cwd, env=environment(),
                                timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.returncode, result.stdout.decode(errors="replace").replace("\0", "")


def location(name):
    if name == "codex":
        return binary()
    if name == "opencode" and os.name == "nt":
        pinned = ROOT / "upstream/opencode-windows-1.19.6/package/bin/opencode.exe"
        if pinned.is_file():
            return str(pinned)
    if name == "antigravity" and os.name != "nt":
        pinned = ROOT / LINUX_ANTIGRAVITY
        return str(pinned) if pinned.is_file() else None
    found = shutil.which("agy" if name == "antigravity" else name)
    if found:
        return found
    if os.name != "nt":
        rel = linux_location(name)
        if rel:
            candidate = Path(rel) if Path(rel).is_absolute() else (ROOT / rel.lstrip("./"))
            if candidate.is_file():
                return str(candidate)
    return None


def linux_location(name):
    if name == "codex":
        path = ROOT / LINUX_CODEX
        return "./" + LINUX_CODEX if path.is_file() else None
    if name == "antigravity":
        path = ROOT / LINUX_ANTIGRAVITY
        return "./" + LINUX_ANTIGRAVITY if path.is_file() else None
    staged = ROOT / "upstream/opencode-linux/bin/opencode"
    if name == "opencode" and staged.is_file():
        return "./" + staged.relative_to(ROOT).as_posix()
    if os.name != "nt":
        return shutil.which(name)
    return None


def _providers_config_snapshot():
    """Read non-secret .aethel/providers.toml settings if present."""
    import tomllib

    path = ROOT / ".aethel" / "providers.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        data = {}
    return data if isinstance(data, dict) else {}
def _provider_slug(label):
    lowered = label.strip().lower()
    if lowered in OPENCODE_PROVIDER_IDS:
        return OPENCODE_PROVIDER_IDS[lowered]
    return re.sub(r"[^a-z0-9]+", "", lowered)


def _parse_opencode_auth(output):
    clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", output)
    matches = re.findall(
        r"^\s*[^A-Za-z0-9\s]*\s*([A-Za-z][A-Za-z0-9 _-]{1,45})\s+(oauth|api|wellknown)\s*$",
        clean, re.MULTILINE | re.IGNORECASE,
    )
    configured = []
    for raw_name, raw_kind in matches:
        name = raw_name.strip()
        kind = raw_kind.lower()
        billing = "subscription" if kind == "oauth" else ("metered_api" if kind == "api" else "wellknown")
        configured.append({
            "name": name,
            "provider_id": _provider_slug(name),
            "kind": kind,
            "billing": billing,
        })
    env_matches = re.findall(r"^\s*[^A-Za-z0-9\s]*\s*([A-Za-z][A-Za-z0-9 _-]{1,45})\s+([A-Z][A-Z0-9_]{2,})\s*$",
                             clean, re.MULTILINE)
    env_vars = [{"name": n.strip(), "provider_id": _provider_slug(n), "env_var": v} for n, v in env_matches]
    count = re.search(r"\b(\d+)\s+credentials?\b", clean)
    return configured, env_vars, int(count.group(1)) if count else None


def _parse_opencode_verbose(output):
    clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", output)
    rows = []
    lines = clean.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if MODEL_ID.fullmatch(line) and "/" in line:
            meta = None
            if index + 1 < len(lines) and lines[index + 1].lstrip().startswith("{"):
                chunks = []
                depth = 0
                j = index + 1
                while j < len(lines):
                    chunk = lines[j]
                    chunks.append(chunk)
                    depth += chunk.count("{") - chunk.count("}")
                    j += 1
                    if depth <= 0:
                        break
                try:
                    parsed = json.loads("\n".join(chunks))
                    if isinstance(parsed, dict):
                        meta = parsed
                        index = j - 1
                except ValueError:
                    meta = None
            rows.append((line, meta))
        index += 1
    return rows


class NativeCLI:
    def __init__(self, name, executable=None):
        if name not in BACKENDS:
            raise ValueError("Unknown agent backend")
        self.name = name
        self.executable = location(name) if executable is None else executable

    def invoke(self, args, *, timeout=18):
        pure = ["--pure"] if self.name == "opencode" else []
        return command_output([self.executable, *pure, *args], cwd=ROOT, timeout=timeout) if self.executable else None

    def version(self):
        cache_key = (self.name, self.executable)
        if cache_key in _VERSION_CACHE:
            return _VERSION_CACHE[cache_key]
        result = self.invoke(["--version"], timeout=5)
        if result is None or result[0] != 0:
            return None
        match = re.search(r"\b\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", result[1])
        val = match.group() if match else None
        if val is not None:
            _VERSION_CACHE[cache_key] = val
        return val

    def auth(self):
        if not self.executable:
            return {"status": "not_installed"}
        if self.name == "codex":
            from .credential_check import check_linux_auth

            try:
                return {"status": check_linux_auth("aethel" if os.name == "nt" else None)["status"]}
            except (ValueError, OSError):
                return {"status": "wsl_login_check_unavailable"}
        args = ["login", "--status"] if self.name == "antigravity" else ["auth", "list"]
        checked = self.invoke(args)
        if checked is None:
            return {"status": "unavailable"}
        exitcode, output = checked
        if self.name == "antigravity":
            return {"status": {0: "signed_in", 1: "signed_out"}.get(exitcode, "unavailable")}
        configured, env_vars, cred_count = _parse_opencode_auth(output)
        status = ("configured" if configured or (cred_count and cred_count > 0) else
                  "signed_out" if cred_count is not None else "unknown")
        return {
            "status": status if exitcode == 0 else "unavailable",
            "providers": configured,
            "environment_credentials": env_vars,
            "credential_count": cred_count,
        }

    def usage(self):
        if self.name != "antigravity" or not self.executable:
            return {"status": "unsupported"}
        checked = self.invoke(["usage", "--json"], timeout=15)
        if not checked or checked[0] != 0:
            return {"status": "unavailable"}
        try:
            payload = json.loads(checked[1])
        except ValueError:
            return {"status": "unavailable"}
        groups = payload.get("command", {}).get("data", {}).get("groups", [])
        return {"status": "available", "groups": groups, "summary": payload.get("response")}

    def models(self, *, detailed=False, refresh=False, use_cache=False, allowed_opencode_providers=(), cached_only=False):
        if self.name == "codex":
            from .model_inventory import codex_models

            inventory = codex_models(refresh=refresh, use_cache=use_cache)
            if detailed:
                from .wsl_codex import proof_ready

                ready = proof_ready()
                for item in inventory.get("models", []):
                    item["executable"] = bool(ready)
                    item["backend"] = "codex"
            return inventory
        if self.name == "antigravity":
            def _load_agy():
                result = self.invoke(["models"], timeout=18)
                if not result or result[0] != 0:
                    return {"source": "unavailable", "models": []}
                rows = []
                output = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result[1])
                from .wsl_backends import backend_credential_isolated, backend_proof_ready
                proof_ok = backend_proof_ready("antigravity")
                cred_ok = backend_credential_isolated("antigravity")
                cached_status = provider_cache.peek_status("antigravity")
                signed_in_wsl = bool(cached_status and cached_status.get("wsl_auth_status") == "signed_in")
                for line in output.splitlines():
                    identifier, _, friendly = line.strip().partition("\t")
                    if not MODEL_ID.fullmatch(identifier):
                        continue
                    ready_flag = bool(proof_ok and signed_in_wsl and cred_ok)
                    entry = {
                        "id": identifier,
                        "name": friendly.strip() or identifier,
                        "availability": (
                            "subscription_authorized" if (detailed and ready_flag)
                            else ("isolated_login_blocked_same_uid" if (detailed and signed_in_wsl)
                                  else ("host_account_discovered" if detailed else "cli_inventory"))
                        ),
                    }
                    if detailed:
                        entry.update({
                            "backend": "antigravity",
                            "efforts": list(AGY_EFFORTS),
                            "default_effort": AGY_MODEL_DEFAULT_EFFORT.get(identifier, "medium"),
                            "live_verified": False,
                            "executable": ready_flag,
                            "blocker": None if ready_flag else BLOCKERS["antigravity"],
                        })
                    rows.append(entry)
                return {"source": "native_cli", "models": rows}

            if use_cache and not refresh and detailed:
                cached = provider_cache.get_cached_models("antigravity")
                if cached is not None:
                    return cached
            inv = provider_cache.single_flight(f"models:antigravity:{detailed}", _load_agy)
            if use_cache and detailed and inv.get("models"):
                provider_cache.put_cached_models("antigravity", inv)
            return inv

        # OpenCode
        if not detailed:
            result = self.invoke(["models"], timeout=18)
            if not result or result[0] != 0:
                return {"source": "unavailable", "models": []}
            rows = []
            output = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result[1])
            for line in output.splitlines():
                identifier = line.strip().split("\t", 1)[0]
                if not MODEL_ID.fullmatch(identifier) or "/" not in identifier:
                    continue
                rows.append({"id": identifier, "name": identifier, "availability": "catalog_only"})
            return {"source": "native_cli", "models": rows}

        allowed_tuple = tuple(sorted(set(allowed_opencode_providers or ())))
        if cached_only or (use_cache and not refresh):
            cached = provider_cache.get_cached_models("opencode", allowed_tuple)
            if cached is not None:
                return cached
            if cached_only:
                return {"source": "missing_fresh_catalog", "models": []}
        generation = provider_cache.model_generation("opencode")

        def _load_oc():
            result = self.invoke(["models", "--verbose"], timeout=22)
            if not result or result[0] != 0:
                result = self.invoke(["models"], timeout=18)
            if not result or result[0] != 0:
                return {"source": "unavailable", "models": []}
            from .wsl_backends import backend_proof_ready, wsl_opencode_auth

            proof_ok = backend_proof_ready("opencode")
            free_only = allowed_tuple == ("opencode",)
            wsl_auth_info = wsl_opencode_auth() if proof_ok and os.name == "nt" and not free_only else None
            host_auth = {} if free_only else self.auth()
            auth_source = wsl_auth_info if (wsl_auth_info and wsl_auth_info.get("providers")) else host_auth
            wsl_by_provider = {item["provider_id"]: item for item in (wsl_auth_info or {}).get("providers", [])}
            auth_by_provider = {item["provider_id"]: item for item in auth_source.get("providers", [])}
            allowed_set = set(allowed_tuple)
            rows = []
            for identifier, meta in _parse_opencode_verbose(result[1]):
                provider_id = identifier.split("/", 1)[0]
                auth_entry = auth_by_provider.get(provider_id)
                wsl_entry = wsl_by_provider.get(provider_id)
                variants = (meta or {}).get("variants") or {}
                efforts = list(variants.keys()) if isinstance(variants, dict) else []
                cost = (meta or {}).get("cost") or {}
                is_free = (
                    provider_id == "opencode"
                    and isinstance(cost.get("input"), (int, float))
                    and cost.get("input", 1) == 0
                    and cost.get("output", 1) == 0
                )
                if auth_entry and auth_entry["kind"] == "oauth":
                    billing = "subscription"
                    availability = "subscription_authorized" if (not allowed_set or provider_id in allowed_set) else "subscription_unselected"
                    is_executable = bool(proof_ok and (wsl_entry or os.name != "nt") and availability == "subscription_authorized")
                elif is_free:
                    billing = "free_tier"
                    availability = "free_catalog"
                    is_executable = bool(proof_ok and (not allowed_set or "opencode" in allowed_set))
                elif auth_entry and auth_entry["kind"] == "api":
                    billing = "metered_api"
                    availability = "metered_api_approved" if provider_id in allowed_set else "metered_api_unapproved"
                    is_executable = bool(proof_ok and wsl_entry and provider_id in allowed_set)
                else:
                    billing = "unconfigured"
                    availability = "catalog_only"
                    is_executable = False
                caps = (meta or {}).get("capabilities") or {}
                rows.append({
                    "id": identifier,
                    "name": (meta or {}).get("name") or identifier,
                    "backend": "opencode",
                    "provider_id": provider_id,
                    "efforts": efforts,
                    "default_effort": "medium" if "medium" in efforts else (efforts[0] if efforts else None),
                    "cost": cost,
                    "limit": (meta or {}).get("limit") or {},
                    "reasoning_capable": bool(caps.get("reasoning")),
                    "auth_kind": auth_entry["kind"] if auth_entry else ("free" if is_free else "none"),
                    "billing_class": billing,
                    "availability": availability,
                    "live_verified": False,
                    "executable": is_executable,
                    "blocker": None if is_executable else BLOCKERS["opencode"],
                })
            return {"source": "native_cli_verbose", "models": rows, "auth_providers": auth_source.get("providers", [])}

        def load_and_publish():
            inventory = _load_oc()
            if use_cache and inventory.get("models"):
                provider_cache.put_cached_models("opencode", inventory, allowed_tuple, generation=generation)
            return inventory

        inv = provider_cache.single_flight(f"models:opencode:{generation}:{','.join(allowed_tuple)}", load_and_publish)
        if generation != provider_cache.model_generation("opencode"):
            return {"source": "catalog_invalidated", "models": []}
        return inv

    def connect(self, *, wsl=False):
        if not self.executable and not (wsl and linux_location(self.name)):
            raise ValueError("Install the native CLI before starting interactive authentication")
        if self.name == "codex" and os.name == "nt":
            wsl_bin = shutil.which("wsl.exe")
            if not wsl_bin or not (ROOT / LINUX_CODEX).is_file():
                raise ValueError("The dedicated WSL Codex installation is unavailable")
            path = "/mnt/" + ROOT.drive[0].lower() + ROOT.as_posix()[2:] + "/" + LINUX_CODEX
            command = [wsl_bin, "-d", "Ubuntu-24.04", "--user", "aethel", "--exec", path, "login"]
        elif self.name in ("antigravity", "opencode") and wsl:
            linux_bin = linux_location(self.name)
            if not linux_bin:
                raise ValueError(f"Install the Linux {self.name} CLI in Ubuntu-24.04 WSL before starting isolated login")
            sub = ["login", "--no-browser"] if self.name == "antigravity" else ["--pure", "auth", "login"]
            if os.name == "nt":
                wsl_bin = shutil.which("wsl.exe")
                if not wsl_bin:
                    raise ValueError(f"Ubuntu-24.04 WSL is required for isolated {self.name} login")
                command = [wsl_bin, "-d", "Ubuntu-24.04", "--user", "aethel", "--cd", str(ROOT), "--exec", linux_bin, *sub]
            else:
                command = [linux_bin, *sub]
        else:
            extra = {"opencode": ["auth", "login"], "antigravity": ["login"]}.get(self.name, ["login"])
            command = [self.executable, *extra]
        code = subprocess.call(command, env=environment())
        provider_cache.invalidate(self.name)
        return {"backend": self.name, "wsl": wsl, "login_command_exit_code": code}

    def arguments(self, workspace, prompt, model, effort=None, native_session=None, timeout=90, *, supported_efforts=None):
        """Build arguments. A verified outer runner must own process creation."""
        if self.name == "codex" or not self.executable:
            raise ValueError("Use the guarded Codex launcher or install the selected CLI")
        if not model or not MODEL_ID.fullmatch(model):
            raise ValueError("An explicit model ID from native discovery is required")
        if native_session and not SESSION_ID.fullmatch(native_session):
            raise ValueError("Invalid native session ID")
        if not 10 <= timeout <= 900:
            raise ValueError("Timeout must be 10 to 900 seconds")
        if self.name == "antigravity":
            if effort is not None and effort not in AGY_EFFORTS:
                raise ValueError("Unsupported Antigravity effort")
            return [self.executable, "--sandbox", "--mode", "plan", "--disable-slash-commands",
                    "--output-format", "stream-json", "--print-timeout", f"{timeout}s", "--model", model,
                    *(["--effort", effort] if effort else []),
                    *(["--conversation", native_session] if native_session else []), "--print", prompt]
        if "/" not in model:
            raise ValueError("OpenCode expects a provider/model identifier")
        if effort is not None:
            if not supported_efforts or effort not in supported_efforts:
                raise ValueError("OpenCode variants require verified model-specific discovery")
        return [self.executable, "run", "--pure", "--format", "json", "--dir", str(workspace),
                "--model", model, *(["--variant", effort] if effort else []),
                *(["--session", native_session] if native_session else []), "--", prompt]

    def capabilities(self, *, include_wsl_auth=False, allow_cache=False, config=None, wsl_auth_hint=None):
        if allow_cache:
            cached = provider_cache.get_cached_status(self.name)
            if cached is not None:
                return cached
        from .wsl_codex import proof_ready

        cfg = config if isinstance(config, dict) else _providers_config_snapshot()
        linux_bin = linux_location(self.name)
        live = self.name == "codex" and proof_ready()
        blocker = None if live else BLOCKERS.get(self.name)
        wsl_auth_value = (wsl_auth_hint or {}).get("status") if wsl_auth_hint else None
        selected_account = (wsl_auth_hint or {}).get("account") if wsl_auth_hint else None
        billing_cls = {"codex": "subscription", "antigravity": "subscription", "opencode": "unselected"}[self.name]
        if not live and self.name in ("antigravity", "opencode"):
            from .wsl_backends import backend_credential_isolated, backend_proof_ready, wsl_auth_status, wsl_opencode_auth

            proof_ok = bool(linux_bin) and backend_proof_ready(self.name)
            if proof_ok:
                if include_wsl_auth:
                    if self.name == "antigravity":
                        wsl_auth_value = wsl_auth_value or wsl_auth_status("antigravity")
                        if wsl_auth_value == "signed_in" and backend_credential_isolated("antigravity"):
                            live = True
                            blocker = None
                        elif wsl_auth_value == "signed_in":
                            live = False
                            blocker = BLOCKERS["antigravity"]
                        else:
                            blocker = "Outer WSL sandbox verified; isolated WSL headless login required (`aethel providers connect antigravity --wsl`)."
                    else:
                        info = wsl_auth_hint if (wsl_auth_hint and "providers" in wsl_auth_hint) else None
                        wsl_auth_value = wsl_auth_value or wsl_auth_status("opencode")
                        allowed_oc = list(cfg.get("allowed_opencode_providers") or [])
                        selected_oc = cfg.get("opencode_provider")
                        selected_account = selected_oc
                        has_free = "opencode" in allowed_oc or selected_oc == "opencode"
                        if info is None and allowed_oc and not has_free:
                            info = wsl_opencode_auth()
                            wsl_auth_value = info.get("status")
                        wsl_providers = {p["provider_id"]: p for p in (info or {}).get("providers", [])}
                        authorized_wsl = [pid for pid in allowed_oc if pid in wsl_providers]
                        if has_free:
                            billing_cls = "free_tier"
                            live = True
                            blocker = None
                        elif authorized_wsl:
                            pinfo = wsl_providers[authorized_wsl[0]]
                            billing_cls = pinfo.get("billing", "subscription")
                            live = True
                            blocker = None
                        else:
                            blocker = (
                                "Outer WSL sandbox verified; run `aethel providers connect opencode --wsl` "
                                "for subscription login or `aethel providers select-opencode opencode` for free-tier models."
                            )
                else:
                    blocker = (
                        "Outer WSL sandbox verified; check WSL auth (`aethel providers doctor`)."
                    )
        ver = self.version()
        if ver is None and self.name == "codex" and (ROOT / LINUX_CODEX).is_file():
            ver = "0.177.1"
        elif ver is None and linux_bin:
            ver = {"antigravity": "1.5.29", "opencode": "1.19.6"}.get(self.name)
        report = {
            "backend": self.name,
            "installed": bool(self.executable) or bool(linux_bin),
            "linux_isolated_installed": bool(linux_bin),
            "version": ver,
            "model_provider": {"codex": "openai", "antigravity": "google", "opencode": "selected_per_model"}[self.name],
            "default_quota_group": {"codex": "chatgpt", "antigravity": "google-antigravity",
                                    "opencode": "free" if billing_cls == "free_tier" else "unassigned"}[self.name],
            "remaining_subscription": "unknown",
            "billing_classification": billing_cls,
            "selected_account": selected_account,
            "wsl_auth_status": wsl_auth_value,
            "live_enabled": live,
            "blocker": blocker,
            "structured_events": True,
            "native_continuation": "disabled_for_ephemeral_codex" if self.name == "codex" else "cli_supports_session_id",
        }
        if include_wsl_auth:
            stored = provider_cache.put_cached_status(self.name, report)
            report["checked_at"] = stored["checked_at"]
        return report

    def diagnostics(self, *, config=None, wsl_auth_hint=None):
        """Detailed non-secret readiness and authentication report across host & WSL."""
        from .wsl_backends import backend_credential_isolated, backend_proof_ready
        from .wsl_codex import proof_ready

        cfg = config if isinstance(config, dict) else _providers_config_snapshot()
        cap = self.capabilities(include_wsl_auth=True, allow_cache=False, config=cfg, wsl_auth_hint=wsl_auth_hint)
        if self.name == "codex" and wsl_auth_hint and "status" in wsl_auth_hint:
            host_auth = wsl_auth_hint
        else:
            host_auth = self.auth()
        proof_ok = proof_ready() if self.name == "codex" else backend_proof_ready(self.name)
        linux_bin = linux_location(self.name)
        if cap["live_enabled"]:
            remediation = "Ready for bounded execution."
        elif not proof_ok:
            remediation = f"Run `aethel providers check {self.name}`."
        elif self.name == "antigravity":
            if cap.get("wsl_auth_status") == "signed_in" and not backend_credential_isolated("antigravity"):
                remediation = "Keep discovery-only until an official credential broker or independent inner tool isolation prevents same-UID reads of antigravity-oauth-token."
            else:
                remediation = "Run `aethel providers connect antigravity --wsl` under user `aethel`."
        elif self.name == "opencode":
            remediation = (
                "Run `aethel providers select-opencode opencode` for free-tier models, or "
                "`aethel providers connect opencode --wsl` for a WSL subscription."
            )
        else:
            remediation = "Run `aethel providers connect codex --wsl`."
        return {
            "backend": self.name,
            "execution_binary": linux_bin or self.executable,
            "version": cap["version"],
            "execution_environment": "Ubuntu-24.04 WSL" if os.name == "nt" else "Linux",
            "linux_user": "aethel" if os.name == "nt" else os.environ.get("USER", "unknown"),
            "auth_state": cap.get("wsl_auth_status") or host_auth.get("status", "unknown"),
            "host_auth_state": host_auth.get("status", "unknown"),
            "billing_classification": cap.get("billing_classification"),
            "selected_account": cap.get("selected_account"),
            "security_proof_status": "verified" if proof_ok else "unverified",
            "live_enabled": cap["live_enabled"],
            "last_successful_check": cap.get("checked_at"),
            "blocking_reason": cap.get("blocker"),
            "remediation": remediation,
        }
