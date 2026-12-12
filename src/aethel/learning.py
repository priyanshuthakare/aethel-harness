"""Project-scoped learning evidence and local recommendations."""

import hashlib
import json
import math
import re
from dataclasses import dataclass

from .context import catalog, select_skills
from .state import now, reject_secrets

CATEGORIES = ("general", "software", "gtm", "clay", "research", "automation")
VERDICTS = ("successful", "partial", "incorrect", "too-slow", "missed-requirement",
            "unnecessary-tool", "repeated-correction", "reusable-workflow")
INTERVENTIONS = {
    "skill": ("missing_skill", "Draft a scoped skill and exercise it on a fixture."),
    "tool-guidance": ("incorrect_tool_guidance", "Verify tool preconditions and revise guidance if reproduced."),
    "context": ("missing_context", "Verify the needed fact and test project-scoped retrieval."),
    "ambiguity": ("instruction_ambiguity", "Clarify the requirement and capture an example."),
    "validation": ("validation_weakness", "Repair the deterministic check for the missed condition."),
    "workflow": ("repeated_workflow", "Extract a script and test idempotency locally."),
    "model": ("model_capability_limitation", "Test the limitation under fixed settings before changing the harness."),
    "dependency": ("external_dependency_failure", "Restore the dependency and verify it locally."),
    "procedure": ("reusable_procedural_knowledge", "Verify a procedure before adding it to memory."),
    "harness": ("potential_harness_evolution", "Test a narrowly scoped skill or instruction on fixed criteria."),
}
CAUSES = ("unknown", "harness", *[key for key in INTERVENTIONS if key not in {"procedure", "harness"}])
TEMPLATES = {
    "software": "Trace the failure across files. Identify the smallest change and exact test steps.",
    "gtm": "Check eligibility, deduplication and suppression. Report missing data and require outreach review.",
    "clay": "Specify stable match keys, deduplication, enrichment order, credit limits and fallback paths.",
    "research": "Separate primary evidence, conflicting claims and missing data. Cite the supplied sources.",
    "automation": "Define inputs, outputs, idempotency, checkpoints and retry boundaries. Use local fixtures.",
}


@dataclass(frozen=True)
class Thresholds:
    correctness: float = 1.0
    repeats: int = 2
    similarity: float = 0.5
    tool_errors: int = 2
    slow_seconds: float = 120
    session_budget: int = 8

    def __post_init__(self):
        if not (0 < self.correctness <= 1 and 0 < self.similarity <= 1 and self.repeats >= 2
                and self.tool_errors >= 1 and math.isfinite(self.slow_seconds) and self.slow_seconds > 0
                and 0 <= self.session_budget <= 8):
            raise ValueError("Invalid learning thresholds")


def evaluation(score, schema, met, total):
    if score is not None and not 0 <= score <= 1:
        raise ValueError("Correctness must be between zero and one")
    if (met is None) != (total is None) or (total is not None and not 0 <= met <= total):
        raise ValueError("Supply both constraint counts with 0 <= met <= total")
    if score is None and schema is None and met is None:
        raise ValueError("Supply at least one evaluation metric")
    return {"correctness": score, "schema_valid": schema, "constraints_met": met, "constraints_total": total}


def words(run):
    return set(re.findall(r"[a-z0-9]{2,}", (run.get("objective") or "").lower()))


def similarity(left, right):
    comparable = ("workspace", "category", "adapter", "provider", "backend", "model_provider", "model", "profile",
                  "reasoning_effort", "explicit_skills", "workflow_template", "memory_enabled")
    if not left.get("model") or any(left.get(key) != right.get(key) for key in comparable):
        return 0.0
    a, b = words(left), words(right)
    return len(a & b) / len(a | b) if a and b else 0.0


def latest(evidence, kind):
    return next((item["data"] for item in reversed(evidence) if item["kind"] == kind), {})


def failing(metrics, limits):
    score, total = metrics.get("correctness"), metrics.get("constraints_total")
    return (score is not None and score < limits.correctness or metrics.get("schema_valid") is False
            or total is not None and metrics.get("constraints_met") != total)


def classify(run, feedback, metrics, limits):
    cause, verdict = feedback.get("cause"), feedback.get("verdict")
    status = run.get("status")
    if status in {"authentication_required", "usage_limit", "provider_unavailable", "network_error"}:
        return "dependency"
    if status == "sandbox_error":
        return "validation"
    if status == "context_error":
        return "context"
    if cause in INTERVENTIONS:
        return cause
    if run.get("tool_errors", 0) >= limits.tool_errors:
        return "tool-guidance"
    if metrics.get("schema_valid") is False:
        return "validation"
    if status in {"partial", "task_failed", "task_unverified"}:
        return "unattributed"
    if verdict == "reusable-workflow":
        return "procedure"
    if failing(metrics, limits) or verdict in {"partial", "incorrect", "missed-requirement", "repeated-correction"}:
        return "unattributed"
    if (verdict in {"too-slow", "unnecessary-tool"} or run.get("retry_count", 0)
            or (run.get("duration_seconds") or 0) > limits.slow_seconds):
        return "efficiency"
    if status != "completed":
        return "unattributed"
    has_success_evidence = metrics.get("correctness") is not None or verdict == "successful"
    return "resolved" if has_success_evidence else "unmeasured"


def recommendation(run, evidence, history, limits=Thresholds()):
    feedback, metrics = latest(evidence, "feedback"), latest(evidence, "evaluation")
    cause = classify(run, feedback, metrics, limits)
    related = []
    if cause not in {"resolved", "unmeasured"}:
        for earlier, records in history:
            if earlier["id"] == run["id"] or similarity(run, earlier) < limits.similarity:
                continue
            if earlier.get("started", "") > run.get("started", ""):
                continue
            previous = latest(records, "evaluation")
            if classify(earlier, latest(records, "feedback"), previous, limits) == cause:
                related.append((earlier["id"], failing(previous, limits)))
    measured = int(failing(metrics, limits)) + sum(flag for _, flag in related)
    proposal = None
    if cause in INTERVENTIONS:
        diagnosis, intervention = INTERVENTIONS[cause]
        reasons = ["prefer_deterministic_or_local_intervention"]
        if cause == "harness":
            reasons = ["user_approval_missing", "no_distinct_evaluated_candidate"]
            if measured < limits.repeats:
                reasons.append("insufficient_repeated_evaluation_evidence")
                intervention = "Reproduce the harness hypothesis with comparable runs and fixed criteria."
            else:
                proposal = "targeted_harness_candidate"
            if limits.session_budget < 8:
                reasons.append("session_budget_insufficient_for_harness2")
        elif cause in {"procedure", "workflow", "context", "skill", "validation", "ambiguity"}:
            proposal = {"procedure": "verify_procedural_memory", "workflow": "test_deterministic_script",
                        "context": "verify_context_retrieval", "validation": "test_deterministic_check",
                        "skill": "review_skill_or_instruction", "ambiguity": "review_skill_or_instruction"}[cause]
        elif cause == "tool-guidance":
            if len(related) + 1 >= limits.repeats:
                proposal = "review_skill_or_instruction"
            else:
                intervention = "Inspect exit codes and dependencies before changing tool guidance."
        elif cause == "dependency":
            reasons = ["external_dependency_failure"]
        if run.get("status") == "sandbox_error":
            intervention, proposal = "Inspect the sandbox failure within the existing permissions.", None
    else:
        diagnosis = "no_intervention_required" if cause == "resolved" else "collect_more_evidence"
        reason, intervention = {
            "resolved": ("objectives_met_in_available_evidence", "Keep the active adapter."),
            "unmeasured": ("insufficient_evaluation_evidence", "Record evaluation or user feedback."),
            "efficiency": ("efficiency_cause_unverified", "Measure comparable tasks and isolate the costly step."),
            "unattributed": ("harness_addressability_unproven", "Reproduce the failure and identify its cause."),
        }[cause]
        reasons = [reason]
    return {
        "run_id": run["id"], "category": run.get("category", "general"), "classification": diagnosis,
        "intervention": intervention, "proposal": proposal, "skip_reasons": reasons,
        "evolution_authorized": False, "duplicate_run_ids": sorted(key for key, _ in related),
        "uncertainty": ("User-attributed cause requires verification." if feedback.get("cause") in INTERVENTIONS
                        else "Observations alone do not identify a cause."),
        "evidence": {"record_ids": [item["id"] for item in evidence], "evaluation": metrics,
                     "feedback_verdict": feedback.get("verdict"), "status": run.get("status"),
                     "adapter": run.get("adapter"), "backend": run.get("backend") or run.get("provider"),
                     "model_provider": run.get("model_provider"), "model": run.get("model"), "profile": run.get("profile"),
                     "reasoning_effort": run.get("reasoning_effort"), "duration_seconds": run.get("duration_seconds"),
                     "tool_calls": sum(run.get("items", {}).get(key, 0)
                                       for key in ("command_execution", "mcp_tool_call", "web_search")),
                     "tool_errors": run.get("tool_errors", 0), "retries": run.get("retry_count", 0),
                     "memory_matches": sum("memory" in item for item in run.get("context", [])),
                     "memory_enabled": run.get("memory_enabled"), "context_failure": run.get("context_failure"),
                     "matched_evaluated_failures": measured},
    }


class Learning:
    def __init__(self, state, project):
        self.state, self.project = state, project
        with state.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS run_evidence (
                id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), kind TEXT NOT NULL,
                source TEXT NOT NULL, provenance TEXT NOT NULL, recorded TEXT NOT NULL, data TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS run_evidence_run ON run_evidence(run_id, recorded)")

    def record(self, run_id, kind, source, provenance, data):
        if (kind not in {"evaluation", "feedback", "proposal"} or not source.strip() or not provenance.strip()
                or len(source) > 100 or len(provenance) > 1000):
            raise ValueError("Invalid evidence metadata")
        payload = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)
        if len(payload) > 2500:
            raise ValueError("Evidence exceeds the local text limit")
        reject_secrets(" ".join((source, provenance, payload)))
        digest = hashlib.sha256(json.dumps([run_id, kind, source, provenance, data], sort_keys=True).encode()).hexdigest()
        with self.state.connect() as db:
            row = db.execute("SELECT status FROM runs WHERE project = ? AND id = ?", (self.project, run_id)).fetchone()
            if row is None or row["status"] == "running":
                raise ValueError("Evidence requires a finished run in this project")
            db.execute("INSERT OR IGNORE INTO run_evidence VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (digest, run_id, kind, source, provenance, now(), payload))
        return {"id": digest, "run_id": run_id, "kind": kind}

    def records(self, run_id=None):
        with self.state.connect() as db:
            rows = db.execute("""SELECT e.* FROM run_evidence e JOIN runs r ON r.id = e.run_id
                                 WHERE r.project = ? AND (? IS NULL OR r.id = ?)
                                 ORDER BY e.recorded, e.rowid""", (self.project, run_id, run_id))
            return [dict(row, data=json.loads(row["data"])) for row in rows]

    def history(self):
        grouped = {}
        for record in self.records():
            grouped.setdefault(record["run_id"], []).append(record)
        return [(run, grouped.get(run["id"], [])) for run in self.state.runs(self.project)]

    def inspect(self, run_id, limits):
        matches = self.state.runs(self.project, run_id)
        if not matches or matches[0]["status"] == "running":
            raise ValueError("A finished run ID was not found in this project")
        run, evidence = matches[0], self.records(run_id)
        return {"objective": run.get("objective"), "evidence_records": evidence,
                "recommendation": recommendation(run, evidence, self.history(), limits)}

    def propose_route(self, run_id, skill, keyword, registry):
        record = self.inspect(run_id, Thresholds())
        if record["recommendation"]["classification"] != "missing_skill":
            raise ValueError("A routing proposal requires user-attributed missing-skill evidence")
        run = self.state.runs(self.project, run_id)[0]
        skills = catalog()
        if skill not in skills or not re.fullmatch(r"[a-z0-9]{2,24}", keyword) or keyword not in words(run):
            raise ValueError("Choose a registered skill and a lowercase keyword from the recorded objective")
        if any(item.get("skill") == skill for item in run.get("context", [])):
            raise ValueError("That skill was already loaded for this run")
        parent, routes = registry.selected(self.project)
        if run.get("adapter") != parent:
            raise ValueError("The recorded adapter is no longer active")
        existing = set(routes.get(skill, skills[skill]["keywords"]))
        if keyword in existing:
            raise ValueError("That keyword is already in the skill's active routing rules")
        task = run["objective"]
        if run.get("workflow_template"):
            task = f"{task}\n\nWorkflow guidance\n{run['workflow_template']}"
        explicit = run.get("explicit_skills", [])
        before = select_skills(task, routes, skills, explicit)
        routes[skill] = sorted(existing | {keyword})
        after = select_skills(task, routes, skills, explicit)
        if skill in before or skill not in after:
            raise ValueError("The keyword does not fix routing for the recorded objective")
        candidate = registry.stage(self.project, routes, expected_parent=parent)
        comparison = registry.evaluate(self.project, candidate, validation_only=True)
        result = {"candidate": candidate, "skill": skill, "keyword": keyword, "validation": comparison,
                  "objective_routing": {"before": before, "after": after}, "deployed": False}
        self.record(run_id, "proposal", "user", "Explicit local skill routing proposal", result)
        return result

    def list(self, limits):
        history, consolidated, seen = self.history(), [], set()
        for run, evidence in history:
            if run["id"] in seen or run["status"] == "running":
                continue
            result = recommendation(run, evidence, history, limits)
            consolidated.append(result)
            seen.update([run["id"], *result["duplicate_run_ids"]])
        return consolidated
