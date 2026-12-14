"""Phase 5 Stage A: Hardened capability registry, deterministic routing, and explainable model selection."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import hashlib
import re
import statistics
from typing import Iterable, Literal

from . import antigravity_profile, model_inventory, provider_cache
from .backends import BACKENDS, BLOCKERS
from .codex import VERIFIED_DEFAULT_MODEL
from .context import is_conversational_task

ROUTING_MODES = ("manual", "smart")
ROUTING_PRESETS = ("balanced", "economy", "quality")
TASK_KINDS = ("greeting", "code_read", "planning", "patch_generation", "review", "general")
EXECUTION_PROFILES = ("context_only", "read_only_workspace", "patch_proposal", "execution")

# Autonomous multi-model execution remains disabled until cross-provider workflow passes live.
AUTONOMOUS_MULTI_MODEL_ENABLED = False


def opaque_account_id(raw: str | None) -> str:
    """Return a non-secret opaque account identifier or 'unknown'."""
    if not raw or not isinstance(raw, str) or not raw.strip():
        return "unknown"
    digest = hashlib.sha256(raw.strip().encode("utf-8")).hexdigest()[:12]
    return f"acct-{digest}"


@dataclass(frozen=True)
class QuotaGroupInfo:
    quota_group_id: str
    account_id: str
    billing_class: str
    shared_with: tuple[str, ...]
    independent_capacity: bool
    remaining_quota: int | str = "unknown"  # int only when directly measured, else "unknown"
    measurement_source: str = "unmeasured"


@dataclass(frozen=True)
class CapabilityProvenance:
    source: str
    verified: bool
    freshness: str  # "fresh" | "cached" | "stale" | "unverified"
    checked_at: float | None = None


@dataclass(frozen=True)
class ModalitySupport:
    text: bool | str = True
    image: bool | str = "unknown"  # True | False | "unknown"


@dataclass(frozen=True)
class PerformanceStats:
    backend: str
    model: str
    transport: str
    sample_count: int = 0
    completion_count: int = 0
    timeout_count: int = 0
    median_latency_ms: float | None = None
    cold_samples: int = 0
    warm_samples: int = 0


@dataclass(frozen=True)
class ModelCapability:
    backend: str
    model: str
    transport: str
    billing_class: str
    quota: QuotaGroupInfo
    efforts: tuple[str, ...] | str  # tuple (empty = verified unsupported) or "unknown"
    authorized: bool
    verification: str
    allowed_profiles: tuple[str, ...]
    modalities: ModalitySupport = field(default_factory=ModalitySupport)
    provenance: CapabilityProvenance = field(
        default_factory=lambda: CapabilityProvenance(source="unknown", verified=False, freshness="unverified")
    )
    blocked_reason: str | None = None
    specializations: tuple[str, ...] = ("general",)
    cost_tier: str = "subscription"  # "free" | "subscription" | "metered"
    perf: PerformanceStats | None = None


@dataclass(frozen=True)
class SelectionDecision:
    mode: str
    preset: str
    task_kind: str
    required_profile: str
    backend: str
    model: str
    effort: str | None
    quota: QuotaGroupInfo
    provenance: CapabilityProvenance
    reason: str
    excluded: tuple[tuple[str, str], ...]
    autonomous_multi_model_enabled: bool = AUTONOMOUS_MULTI_MODEL_ENABLED

    @property
    def quota_group(self) -> str:
        return self.quota.quota_group_id

    @property
    def billing_class(self) -> str:
        return self.quota.billing_class


def classify_task(prompt: str) -> str:
    """Deterministically classify a user prompt without calling any model."""
    text = (prompt or "").strip()
    lower = text.lower()
    if is_conversational_task(text):
        return "greeting"
    if re.search(r"\b(review|audit|inspect|check|find\s+bugs?|security|vulnerab)\b", lower):
        return "review"
    if re.search(r"\b(patch|implement|refactor|fix|edit|write\s+code|add\s+test|create\s+file|unified\s+diff)\b", lower):
        return "patch_generation"
    if re.search(r"\b(plan|design|architect|spec|specification|roadmap|proposal)\b", lower):
        return "planning"
    if re.search(r"\b(read|summarize|explain|what\s+does|where\s+is|list|show)\b", lower):
        return "code_read"
    return "general"


def collect_performance_telemetry(state=None, project: str = "default", *, limit: int = 50,
                                  task_kind: str | None = None) -> dict[tuple[str, str, str], PerformanceStats]:
    """Summarize non-secret execution latency/timeouts from SQLite runs."""
    if state is None or task_kind is None or limit < 1:
        return {}
    try:
        rows = state.runs(project)[:limit]
    except Exception:
        return {}
    buckets: dict[tuple[str, str, str], list[dict]] = {}
    for row in rows:
        rep = row.get("report") if isinstance(row.get("report"), dict) else row
        if not isinstance(rep, dict):
            continue
        backend = str(rep.get("backend") or rep.get("provider") or "").strip()
        model = str(rep.get("model") or "").strip()
        objective = rep.get("objective")
        if not backend or not model or not isinstance(objective, str) or classify_task(objective) != task_kind:
            continue
        timings = rep.get("timings") if isinstance(rep.get("timings"), dict) else {}
        if type(timings.get("warm_session")) is bool:
            transport = "persistent"
        elif type(timings.get("native_cli_wall_ms")) in (int, float):
            transport = "one_shot"
        else:
            continue
        buckets.setdefault((backend, model, transport), []).append(rep)
    out: dict[tuple[str, str, str], PerformanceStats] = {}
    for key, items in buckets.items():
        latencies = [
            float(it["duration_seconds"]) * 1000.0
            for it in items
            if it.get("status") == "completed" and isinstance(it.get("duration_seconds"), (int, float))
        ]
        timeouts = sum(1 for it in items if it.get("status") in ("timeout", "cancelled"))
        completions = sum(1 for it in items if it.get("status") == "completed")
        warm = sum(1 for it in items if isinstance(it.get("timings"), dict) and it["timings"].get("warm_session"))
        cold = len(items) - warm
        out[key] = PerformanceStats(
            backend=key[0],
            model=key[1],
            transport=key[2],
            sample_count=len(items),
            completion_count=completions,
            timeout_count=timeouts,
            median_latency_ms=round(statistics.median(latencies), 2) if latencies else None,
            cold_samples=cold,
            warm_samples=warm,
        )
    return out


class CapabilityRegistry:
    """Hardened dynamic capability registry built from local proofs, caches, and telemetry."""

    def __init__(self, entries: Iterable[ModelCapability]):
        self._entries = tuple(entries)

    @property
    def entries(self) -> tuple[ModelCapability, ...]:
        return self._entries

    def quota_summary(self) -> list[dict]:
        seen: dict[str, QuotaGroupInfo] = {}
        for entry in self._entries:
            seen.setdefault(entry.quota.quota_group_id, entry.quota)
        return [
            {
                "quota_group": q.quota_group_id,
                "account_id": q.account_id,
                "billing_class": q.billing_class,
                "shared_with": list(q.shared_with),
                "independent_capacity": q.independent_capacity,
                "remaining_quota": q.remaining_quota,
                "measurement_source": q.measurement_source,
            }
            for q in seen.values()
        ]

    def eligible(
        self,
        *,
        enabled_backends: Iterable[str] = ("codex", "opencode"),
        allow_metered: bool = False,
        required_profile: str = "read_only_workspace",
        requires_image: bool = False,
    ) -> list[ModelCapability]:
        enabled = set(enabled_backends)
        return [
            e for e in self._entries
            if e.backend in enabled
            and e.authorized
            and e.blocked_reason is None
            and e.quota.remaining_quota != 0
            and (allow_metered or e.billing_class != "metered_api")
            and required_profile in e.allowed_profiles
            and (not requires_image or e.modalities.image is True)
        ]

    @classmethod
    def from_cached_discovery(
        cls,
        *,
        state=None,
        project: str = "default",
        codex_verified: bool = True,
        opencode_verified: bool = True,
        allowed_opencode_providers: tuple[str, ...] = ("opencode",),
        cache_dir=provider_cache.CACHE_DIR,
        antigravity_report: dict | None = None,
        telemetry_task_kind: str | None = None,
    ) -> "CapabilityRegistry":
        """Build a registry strictly from cached metadata without synchronous discovery."""
        codex_status = provider_cache.peek_status("codex", cache_dir=cache_dir) or {}
        codex_models_cache = provider_cache.get_cached_models("codex", cache_dir=cache_dir)
        oc_status = provider_cache.peek_status("opencode", cache_dir=cache_dir) or {}
        oc_models_cache = provider_cache.get_cached_models(
            "opencode", tuple(sorted(allowed_opencode_providers)), cache_dir=cache_dir
        )
        codex_list = (codex_models_cache or {}).get("models") or [
            {"id": VERIFIED_DEFAULT_MODEL, "supported_efforts": ["low", "medium", "high"], "verification": "prior_live_verification"}
        ]
        oc_rows = (oc_models_cache or {}).get("models") or [
            {"id": "opencode/deepseek-v4.1-flash-free", "billing_class": "free_tier"},
            {"id": "opencode/big-pickle", "billing_class": "free_tier"},
        ]
        oc_free = [r["id"] for r in oc_rows if isinstance(r, dict) and r.get("billing_class") == "free_tier"]
        oc_metered = [r["id"] for r in oc_rows if isinstance(r, dict) and r.get("billing_class") == "metered_api"]
        telemetry = collect_performance_telemetry(state, project, task_kind=telemetry_task_kind)
        return cls.from_local_state(
            codex_verified=codex_verified,
            opencode_verified=opencode_verified,
            codex_models=codex_list,
            codex_freshness=("stale" if codex_status.get("stale") else ("cached" if codex_models_cache else "unverified")),
            codex_checked_at=codex_status.get("checked_at"),
            codex_account=codex_status.get("account"),
            opencode_free_models=oc_free or ("opencode/deepseek-v4.1-flash-free", "opencode/big-pickle"),
            opencode_metered_models=oc_metered,
            opencode_freshness=("stale" if oc_status.get("stale") else ("cached" if oc_models_cache else "unverified")),
            opencode_checked_at=oc_status.get("checked_at"),
            antigravity_report=antigravity_report,
            telemetry=telemetry,
        )

    @classmethod
    def from_local_state(
        cls,
        *,
        codex_verified: bool = True,
        opencode_verified: bool = True,
        codex_models: Iterable[dict] | None = None,
        codex_freshness: str = "fresh",
        codex_checked_at: float | None = None,
        codex_account: str | None = None,
        opencode_free_models: Iterable[str] = (
            "opencode/deepseek-v4.1-flash-free",
            "opencode/big-pickle",
        ),
        opencode_metered_models: Iterable[str] = (),
        opencode_freshness: str = "fresh",
        opencode_checked_at: float | None = None,
        antigravity_report: dict | None = None,
        telemetry: dict[tuple[str, str, str], PerformanceStats] | None = None,
    ) -> "CapabilityRegistry":
        items: list[ModelCapability] = []
        telemetry = telemetry or {}

        # Codex quota group
        cx_quota = QuotaGroupInfo(
            quota_group_id="chatgpt_subscription",
            account_id=opaque_account_id(codex_account or "chatgpt_wsl"),
            billing_class="subscription",
            shared_with=("codex", "opencode_codex_bridge_if_authorized"),
            independent_capacity=False,
            remaining_quota="unknown",
            measurement_source="unmeasured",
        )

        if codex_models is None:
            raw_codex = model_inventory.codex_models()
            codex_list = raw_codex.get("models", []) if isinstance(raw_codex, dict) else list(raw_codex)
        else:
            codex_list = list(codex_models)
        for m in codex_list:
            if isinstance(m, str):
                mid, effs, verif, img = m, "unknown", None, "unknown"
            else:
                mid = m["id"]
                raw_effs = m.get("supported_efforts")
                if raw_effs is None:
                    raw_effs = m.get("efforts")
                effs = tuple(raw_effs) if isinstance(raw_effs, (list, tuple)) else "unknown"
                verif = m.get("verification")
                img = m.get("supports_image") if isinstance(m.get("supports_image"), bool) else "unknown"
            prov = CapabilityProvenance(
                source="codex_app_server_model_list" if effs != "unknown" else "local_fallback",
                verified=bool(codex_verified and effs != "unknown"),
                freshness=codex_freshness,
                checked_at=codex_checked_at,
            )
            perf = telemetry.get(("codex", mid, "persistent"))
            items.append(
                ModelCapability(
                    backend="codex",
                    model=mid,
                    transport="persistent_wsl_codex",
                    billing_class="subscription",
                    quota=cx_quota,
                    efforts=effs,
                    authorized=bool(codex_verified),
                    verification=verif or (
                        "prior_live_verification" if mid == VERIFIED_DEFAULT_MODEL else "account_available"
                    ),
                    allowed_profiles=("context_only", "read_only_workspace", "patch_proposal", "execution"),
                    modalities=ModalitySupport(text=True, image=img),
                    provenance=prov,
                    blocked_reason=None if codex_verified else "Codex WSL isolation proof unverified",
                    specializations=("planning", "review", "patch_generation", "code_read", "general"),
                    cost_tier="subscription",
                    perf=perf,
                )
            )

        # OpenCode free-tier quota group
        oc_free_quota = QuotaGroupInfo(
            quota_group_id="opencode_free_tier",
            account_id="free-tier-anonymous",
            billing_class="free_tier",
            shared_with=("opencode_free_models",),
            independent_capacity=True,
            remaining_quota="unknown",
            measurement_source="rate_limited_unmeasured",
        )
        for mid in opencode_free_models:
            specs = (
                ("greeting", "code_read", "patch_generation", "general")
                if "flash" in mid or "mini" in mid
                else ("code_read", "review", "patch_generation", "general")
            )
            prov = CapabilityProvenance(
                source="opencode_cli_models",
                verified=bool(opencode_verified),
                freshness=opencode_freshness,
                checked_at=opencode_checked_at,
            )
            perf = telemetry.get(("opencode", mid, "one_shot"))
            items.append(
                ModelCapability(
                    backend="opencode",
                    model=mid,
                    transport="bounded_one_shot_wsl_opencode",
                    billing_class="free_tier",
                    quota=oc_free_quota,
                    efforts=(),  # Free-tier models here expose no verified reasoning effort levels
                    authorized=bool(opencode_verified),
                    verification="account_available",
                    allowed_profiles=("context_only", "read_only_workspace", "patch_proposal", "execution"),
                    modalities=ModalitySupport(text=True, image="unknown"),
                    provenance=prov,
                    blocked_reason=None if opencode_verified else "OpenCode WSL isolation proof unverified",
                    specializations=specs,
                    cost_tier="free",
                    perf=perf,
                )
            )

        # OpenCode metered models (strictly excluded unless explicitly authorized)
        oc_metered_quota = QuotaGroupInfo(
            quota_group_id="opencode_metered_api",
            account_id="unconfigured",
            billing_class="metered_api",
            shared_with=(),
            independent_capacity=False,
            remaining_quota="unknown",
            measurement_source="unmeasured",
        )
        for mid in opencode_metered_models:
            items.append(
                ModelCapability(
                    backend="opencode",
                    model=mid,
                    transport="bounded_one_shot_wsl_opencode",
                    billing_class="metered_api",
                    quota=oc_metered_quota,
                    efforts="unknown",
                    authorized=False,
                    verification="metered_blocked",
                    allowed_profiles=(),
                    modalities=ModalitySupport(text=True, image="unknown"),
                    provenance=CapabilityProvenance(source="opencode_cli_models", verified=False, freshness=opencode_freshness),
                    blocked_reason="Metered API models require explicit authorization",
                    specializations=("planning", "review", "patch_generation", "general"),
                    cost_tier="metered",
                )
            )

        # Antigravity (remains blocked until same-UID credential isolation is resolved)
        ag_ready = antigravity_profile.readiness(
            antigravity_report or {}, authenticated=True, discovered=True
        )
        ag_blocked = BLOCKERS.get("antigravity") or ag_ready.get("blocker") or "Antigravity blocked"
        ag_quota = QuotaGroupInfo(
            quota_group_id="google_oauth_blocked",
            account_id="google-oauth-isolated-blocked",
            billing_class="google_subscription",
            shared_with=("antigravity",),
            independent_capacity=True,
            remaining_quota="unknown",
            measurement_source="blocked_by_credential_boundary",
        )
        items.append(
            ModelCapability(
                backend="antigravity",
                model="gemini-4-hydrogen",
                transport="wsl_bwrap_blocked",
                billing_class="google_subscription",
                quota=ag_quota,
                efforts=("low", "medium", "high"),
                authorized=False,
                verification="blocked_same_uid_cli_home",
                allowed_profiles=(),
                modalities=ModalitySupport(text=True, image="unknown"),
                provenance=CapabilityProvenance(source="agy_cli_probe", verified=False, freshness="cached"),
                blocked_reason=ag_blocked,
                specializations=("planning", "review", "general"),
                cost_tier="subscription",
            )
        )

        return cls(items)


def select_model(
    registry: CapabilityRegistry,
    prompt: str,
    *,
    mode: str = "smart",
    preset: str = "balanced",
    enabled_backends: Iterable[str] = ("codex", "opencode"),
    manual_backend: str = "codex",
    manual_model: str | None = None,
    manual_effort: str | None = "medium",
    allow_metered: bool = False,
    required_profile: str = "read_only_workspace",
    requires_image: bool = False,
) -> SelectionDecision:
    """Select an authorized backend/model/effort with hard capability filters and explanation."""
    if mode not in ROUTING_MODES:
        raise ValueError(f"Unsupported routing mode: {mode}")
    if preset not in ROUTING_PRESETS:
        raise ValueError(f"Unsupported routing preset: {preset}")
    if manual_backend not in BACKENDS:
        raise ValueError(f"Unsupported backend: {manual_backend}")
    if required_profile not in EXECUTION_PROFILES:
        raise ValueError(f"Unsupported execution profile: {required_profile}")

    task_kind = classify_task(prompt)
    enabled = set(enabled_backends)
    excluded: list[tuple[str, str]] = []
    candidates: list[ModelCapability] = []

    for entry in registry.entries:
        if entry.backend not in enabled:
            excluded.append((f"{entry.backend}:{entry.model}", "backend not enabled"))
            continue
        if entry.blocked_reason:
            excluded.append((f"{entry.backend}:{entry.model}", entry.blocked_reason))
            continue
        if not entry.authorized:
            excluded.append((f"{entry.backend}:{entry.model}", "not authorized"))
            continue
        if entry.quota.remaining_quota == 0:
            excluded.append((f"{entry.backend}:{entry.model}", "known quota is 0"))
            continue
        if entry.billing_class == "metered_api" and not allow_metered:
            excluded.append((f"{entry.backend}:{entry.model}", "metered API disabled"))
            continue
        if required_profile not in entry.allowed_profiles:
            excluded.append((f"{entry.backend}:{entry.model}", f"profile {required_profile} not verified"))
            continue
        if requires_image and entry.modalities.image is not True:
            excluded.append((f"{entry.backend}:{entry.model}", f"image modality={entry.modalities.image}"))
            continue
        candidates.append(entry)

    def _resolve_effort(entry: ModelCapability, requested: str | None) -> str | None:
        if entry.efforts == "unknown":
            if requested is not None and mode == "manual":
                raise ValueError(f"Reasoning effort support for {entry.model} is unknown")
            return None
        if not entry.efforts:
            if requested is not None and mode == "manual":
                raise ValueError(f"{entry.model} does not support configurable reasoning efforts")
            return None
        if requested is not None:
            if requested in entry.efforts:
                return requested
            if mode == "manual":
                raise ValueError(f"Unsupported effort {requested!r} for {entry.model}; supported={entry.efforts}")
        return entry.efforts[0]

    if mode == "manual":
        for entry in candidates:
            if entry.backend == manual_backend and (manual_model is None or entry.model == manual_model):
                effort = _resolve_effort(entry, manual_effort)
                return SelectionDecision(
                    mode="manual",
                    preset=preset,
                    task_kind=task_kind,
                    required_profile=required_profile,
                    backend=entry.backend,
                    model=entry.model,
                    effort=effort,
                    quota=entry.quota,
                    provenance=entry.provenance,
                    reason=(
                        f"Manual selection: {entry.backend}/{entry.model} "
                        f"[profile={required_profile}, quota={entry.quota.quota_group_id}, remaining={entry.quota.remaining_quota}]"
                    ),
                    excluded=tuple(excluded),
                )
        raise ValueError(f"Manual selection {manual_backend}/{manual_model} is not authorized or eligible")

    if not candidates:
        if any(reason == "known quota is 0" for _, reason in excluded):
            raise ValueError("No authorized eligible models available for Smart Mode (known quota is 0)")
        raise ValueError("No authorized eligible models available for Smart Mode")

    def _perf_penalty(entry: ModelCapability) -> int:
        # Advisory only when >= 2 samples exist; never treat insufficient data as definitive.
        if entry.perf is None or entry.perf.sample_count < 2:
            return 0
        if entry.perf.completion_count == 0 and entry.perf.timeout_count >= 2:
            return -1
        return 1 if entry.perf.completion_count > entry.perf.timeout_count else 0

    def _score(entry: ModelCapability) -> tuple[int, int, int, int, int]:
        spec_match = 1 if task_kind in entry.specializations else 0
        free_bonus = 1 if entry.cost_tier == "free" else 0
        live_bonus = 1 if entry.verification == "prior_live_verification" else 0
        flash_bonus = 1 if "flash" in entry.model else 0
        perf_adj = _perf_penalty(entry)

        if preset == "economy":
            return (free_bonus, perf_adj, flash_bonus, spec_match, live_bonus)
        if preset == "quality":
            sub_bonus = 1 if entry.backend == "codex" else 0
            return (sub_bonus, perf_adj, live_bonus, spec_match, 1 if entry.model == VERIFIED_DEFAULT_MODEL else 0)
        if task_kind in ("greeting", "code_read"):
            return (free_bonus, perf_adj, flash_bonus, spec_match, live_bonus)
        sub_bonus = 1 if entry.backend == "codex" else 0
        return (sub_bonus, perf_adj, spec_match, live_bonus, 1 if entry.model == VERIFIED_DEFAULT_MODEL else 0)

    chosen = max(candidates, key=_score)
    desired: str | None = None
    if isinstance(chosen.efforts, tuple) and chosen.efforts:
        if preset == "quality" and task_kind in ("planning", "review", "patch_generation"):
            desired = "high" if "high" in chosen.efforts else ("medium" if "medium" in chosen.efforts else chosen.efforts[0])
        elif preset == "economy" or task_kind == "greeting":
            desired = "low" if "low" in chosen.efforts else chosen.efforts[0]
        else:
            desired = "medium" if "medium" in chosen.efforts else chosen.efforts[0]
    effort = _resolve_effort(chosen, desired)

    perf_note = ""
    if chosen.perf and chosen.perf.sample_count >= 2:
        perf_note = f", telemetry={chosen.perf.completion_count}/{chosen.perf.sample_count} ok"
    else:
        perf_note = ", telemetry=insufficient"

    reason = (
        f"Smart({preset}) selected {chosen.backend}/{chosen.model}"
        + (f" ({effort})" if effort else "")
        + f" for {task_kind} [profile={required_profile}, quota={chosen.quota.quota_group_id}, "
        + f"remaining={chosen.quota.remaining_quota}, freshness={chosen.provenance.freshness}{perf_note}]"
    )
    return SelectionDecision(
        mode="smart",
        preset=preset,
        task_kind=task_kind,
        required_profile=required_profile,
        backend=chosen.backend,
        model=chosen.model,
        effort=effort,
        quota=chosen.quota,
        provenance=chosen.provenance,
        reason=reason,
        excluded=tuple(excluded),
    )


def select_execution_route(prompt, *, state, project, preset, requires_image=False,
                           required_profile="read_only_workspace"):
    """Only offer the currently live-qualified subscription transport and effort."""
    from .agent_service import settings
    from .wsl_codex import proof_ready

    config = settings(state)
    if "codex" not in config["enabled"] or not proof_ready():
        raise ValueError("No execution-qualified backend is ready for Smart Mode")
    registry = CapabilityRegistry.from_cached_discovery(
        state=state, project=project, telemetry_task_kind=classify_task(prompt),
    )
    eligible = CapabilityRegistry([
        replace(entry, efforts=("medium",)) for entry in registry.entries
        if entry.backend == "codex" and entry.model == VERIFIED_DEFAULT_MODEL
        and isinstance(entry.efforts, tuple) and "medium" in entry.efforts
    ])
    decision = select_model(eligible, prompt, preset=preset, enabled_backends=("codex",),
                            requires_image=requires_image, required_profile=required_profile)
    return replace(decision, reason=decision.reason + " [Codex Sol Medium is the qualified persistent route]")


def preview_route(
    prompt: str,
    *,
    state=None,
    project: str = "default",
    mode: str = "smart",
    preset: str = "balanced",
    enabled_backends: Iterable[str] = ("codex", "opencode"),
    manual_backend: str = "codex",
    manual_model: str | None = None,
    manual_effort: str | None = None,
    allowed_opencode_providers: tuple[str, ...] = ("opencode",),
    required_profile: str = "read_only_workspace",
    requires_image: bool = False,
    execution_qualified: bool = False,
) -> dict:
    """Preview the route from cached capabilities and check readiness for execution previews."""
    prompt = prompt or "hi"
    try:
        if execution_qualified and mode == "smart":
            decision = select_execution_route(
                prompt, state=state, project=project, preset=preset,
                required_profile=required_profile, requires_image=requires_image,
            )
        else:
            if execution_qualified and mode == "manual":
                from .agent_service import resolve_selection, settings

                model, effort = resolve_selection(settings(state), manual_backend, manual_model, manual_effort)
                kind = "persistent read-only" if manual_backend == "codex" else "chat-only, one-shot Plan"
                return {"mode": mode, "preset": preset, "task_kind": classify_task(prompt),
                        "required_profile": required_profile, "backend": manual_backend, "model": model,
                        "effort": effort, "eligible": True, "reason": f"Manual {manual_backend} ({kind})",
                        "autonomous_multi_model_enabled": False}
            registry = CapabilityRegistry.from_cached_discovery(
                state=state, project=project, allowed_opencode_providers=allowed_opencode_providers,
                telemetry_task_kind=classify_task(prompt),
            )
            decision = select_model(
                registry, prompt, mode=mode, preset=preset, enabled_backends=enabled_backends,
                manual_backend=manual_backend, manual_model=manual_model, manual_effort=manual_effort,
                required_profile=required_profile, requires_image=requires_image,
            )
    except ValueError as error:
        if not execution_qualified:
            raise
        return {
            "mode": mode,
            "preset": preset,
            "task_kind": classify_task(prompt),
            "required_profile": required_profile,
            "eligible": False,
            "reason": str(error),
            "autonomous_multi_model_enabled": AUTONOMOUS_MULTI_MODEL_ENABLED,
        }
    return {
        "mode": decision.mode,
        "preset": decision.preset,
        "task_kind": decision.task_kind,
        "required_profile": decision.required_profile,
        "backend": decision.backend,
        "model": decision.model,
        "effort": decision.effort,
        "eligible": True,
        "quota_group": decision.quota.quota_group_id,
        "account_id": decision.quota.account_id,
        "remaining_quota": decision.quota.remaining_quota,
        "provenance": {
            "source": decision.provenance.source,
            "verified": decision.provenance.verified,
            "freshness": decision.provenance.freshness,
        },
        "reason": decision.reason,
        "excluded": [{"target": t, "reason": r} for t, r in decision.excluded],
        "autonomous_multi_model_enabled": decision.autonomous_multi_model_enabled,
    }


def capabilities_payload(
    *,
    state=None,
    project: str = "default",
    backend: str | None = None,
    allowed_opencode_providers: tuple[str, ...] = ("opencode",),
) -> list[dict]:
    """Return non-secret capability entries from cached discovery without blocking."""
    reg = CapabilityRegistry.from_cached_discovery(
        state=state, project=project, allowed_opencode_providers=allowed_opencode_providers,
    )
    rows = []
    for e in reg.entries:
        if backend and e.backend != backend:
            continue
        rows.append({
            "backend": e.backend,
            "model": e.model,
            "transport": e.transport,
            "authorized": e.authorized,
            "billing_class": e.billing_class,
            "allowed_profiles": list(e.allowed_profiles),
            "efforts": list(e.efforts) if isinstance(e.efforts, tuple) else e.efforts,
            "modalities": {"text": e.modalities.text, "image": e.modalities.image},
            "provenance": {
                "source": e.provenance.source,
                "verified": e.provenance.verified,
                "freshness": e.provenance.freshness,
            },
            "blocked_reason": e.blocked_reason,
            "perf": {
                "samples": e.perf.sample_count,
                "completions": e.perf.completion_count,
                "timeouts": e.perf.timeout_count,
                "median_ms": e.perf.median_latency_ms,
            } if e.perf else None,
        })
    return rows


def quota_payload(
    *,
    state=None,
    project: str = "default",
    allowed_opencode_providers: tuple[str, ...] = ("opencode",),
) -> list[dict]:
    """Return opaque account/quota group summary without inventing remaining capacity."""
    reg = CapabilityRegistry.from_cached_discovery(
        state=state, project=project, allowed_opencode_providers=allowed_opencode_providers,
    )
    return reg.quota_summary()
