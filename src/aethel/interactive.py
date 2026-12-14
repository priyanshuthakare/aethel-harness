"""Interactive terminal entry point over Textual TUI with plain REPL fallback."""

import json
import shlex
from pathlib import Path

from .agent_events import terminal_text
from .agent_service import _opencode_allowed, run_turn, settings as provider_settings
from .backends import BACKENDS, BLOCKERS, NativeCLI
from .codex import VERIFIED_DEFAULT_MODEL
from .runtime import project_id
from .edits import local_edit, parse_edit
from .sessions import Sessions
from .smart_mode import (
    AUTONOMOUS_MULTI_MODEL_ENABLED,
    ROUTING_PRESETS,
    capabilities_payload,
    preview_route,
    quota_payload,
    select_execution_route,
)
from .wsl_codex import PersistentWslCodex

HELP = (
    "/provider [backend]        Select or list native agent backends\n"
    "/model [id]                Select by exact ID or discover models\n"
    "/reasoning [effort]        Inspect or set a supported reasoning effort\n"
    "/mode [manual|smart [p]]   Set manual or Smart Mode (balanced/economy/quality)\n"
    "/route [prompt]            Preview offline routing decision & explanation\n"
    "/capabilities [backend]    Inspect cached model capabilities & provenance\n"
    "/quota                     Inspect opaque quota groups & unknown balances\n"
    "/prewarm                   Prepare Codex without starting a model turn\n"
    "/status                    Show workspace, adapter, and authentication\n"
    "/project NAME [DIR]    Select a project and optional workspace\n"
    "/edit FILES -- TASK    Ask Codex for a Python or JSON diff\n"
    "/diff                  Review the latest pending change\n"
    "/apply DIGEST          Approve a reviewed change\n"
    "/test                  Run isolated Python unittest discovery\n"
    "/rollback DIGEST       Approve the inverse change\n"
    "/rename NAME           Rename the active session\n"
    "/sessions              List portable sessions\n"
    "/new                   Start a fresh session with the next task\n"
    "/resume SESSION_ID     Continue from local history on the current backend\n"
    "/handoff [SESSION_ID]  Inspect bounded portable handoff payload\n"
    "/memory [query]        Review project memory\n"
    "/skills                List skills\n"
    "/feedback RUN_ID ...   Record user feedback through runs feedback\n"
    "/learn [command]       Review learning evidence or recommendations\n"
    "/compact               Keep only the latest turn in future handoffs\n"
    "/help                  Show commands\n"
    "/exit                  Leave Aethel"
)


def show(data):
    print(json.dumps(data, ensure_ascii=True, indent=2), flush=True)


class Terminal:
    def __init__(self, state, project, workspace=None, *, backend="codex"):
        self.state = state
        self.project = project
        self.workspace = Path(workspace or Path.cwd()).resolve()
        self.backend, self.model, self.effort = backend, None, None
        self.routing_mode, self.routing_preset = "manual", "balanced"
        self.session = None
        self.inventory = {}
        self._persistent_codex = PersistentWslCodex()

    def close(self):
        self._persistent_codex.close()

    def models(self, *, refresh=False):
        if refresh or self.backend not in self.inventory:
            self.inventory[self.backend] = NativeCLI(self.backend).models(
                detailed=True, refresh=refresh, use_cache=not refresh,
                allowed_opencode_providers=sorted(_opencode_allowed(provider_settings(self.state))),
            )
        return self.inventory[self.backend]

    def slash(self, line):
        from .cli import dispatch, parser

        if line.startswith("/edit "):
            paths, task = parse_edit(line)
            self.task(task, edit_paths=paths)
            return True
        command, *values = shlex.split(line)
        sessions = Sessions(self.state, self.project)
        if command == "/exit":
            return False
        if command in {"/diff", "/apply", "/rollback", "/test"}:
            print(local_edit(self.state, self.project, self.workspace, self.session, line))
        elif command == "/help":
            print(HELP)
        elif command == "/provider":
            if not values:
                show([NativeCLI(name).capabilities() for name in BACKENDS])
            elif len(values) == 1 and values[0] in BACKENDS:
                self.backend, self.model, self.effort = values[0], None, None
                if self.backend == "opencode":
                    print("OpenCode is discovery-only in this beta.")
                if self.backend in BLOCKERS:
                    print(BLOCKERS[self.backend])
            else:
                raise ValueError("Choose codex, antigravity, or opencode")
        elif command == "/model":
            refresh = values == ["--refresh"]
            inventory = self.models(refresh=refresh)
            if not values or refresh:
                show(inventory)
            elif len(values) == 1 and any(row["id"] == values[0] for row in inventory["models"]):
                self.model, self.effort = values[0], None
            else:
                raise ValueError("Choose an exact model ID from /model")
        elif command == "/reasoning":
            selected = self.model or (VERIFIED_DEFAULT_MODEL if self.backend == "codex" else None)
            rows = self.models()["models"]
            efforts = next((row.get("efforts", []) for row in rows if row["id"] == selected), [])
            if not values:
                show({"configured": self.effort, "supported": efforts})
            elif len(values) == 1 and values[0] in efforts:
                self.effort = values[0]
            else:
                raise ValueError("There is no verified support for that effort on the selected model")
        elif command == "/status":
            from .registry import Registry

            show({"project": self.project, "workspace": str(self.workspace), "backend": self.backend,
                  "model": self.model or ("runtime default" if self.backend == "codex" else None),
                  "reasoning": self.effort or ("medium" if self.backend == "codex" else None), "session": self.session,
                  "adapter": Registry(self.state).active(self.project), "auth": NativeCLI(self.backend).auth()})
        elif command == "/project" and 1 <= len(values) <= 2:
            path = Path(values[1]).resolve(strict=True) if len(values) == 2 else self.workspace
            if not path.is_dir():
                raise ValueError("Project workspace must be a directory")
            self.project, self.workspace, self.session = project_id(values[0]), path, None
        elif command == "/new":
            self.session = None
        elif command == "/rename":
            show(sessions.rename(self.session, " ".join(values)))
        elif command == "/sessions":
            show(sessions.list())
        elif command == "/resume" and len(values) == 1:
            row = sessions.get(values[0])
            self.session, self.workspace = row["id"], Path(row["workspace"])
            show({"session": self.session, "backend": self.backend, "continuation": "portable"})
        elif command == "/handoff":
            target = values[0] if values else self.session
            if not target:
                raise ValueError("Select or resume a session first")
            show(sessions.handoff_preview(target, target_backend=self.backend))
        elif command == "/compact" and self.session:
            show(sessions.compact(self.session))
        elif command == "/memory":
            show(self.state.memory(self.project, " ".join(values) if values else None, limit=10))
        elif command == "/skills":
            from .context import catalog

            show(catalog())
        elif command == "/prewarm" and not values:
            if "codex" not in provider_settings(self.state)["enabled"]:
                raise ValueError("Codex is disabled")
            self._persistent_codex.scope(self.project, self.workspace, self.session)
            show(self._persistent_codex.prewarm(self.workspace))
        elif command == "/mode":
            if not values:
                show({"mode": self.routing_mode, "preset": self.routing_preset,
                      "autonomous_multi_model": AUTONOMOUS_MULTI_MODEL_ENABLED})
            elif values[0] == "manual" and len(values) == 1:
                self.routing_mode = "manual"
                show({"mode": self.routing_mode, "preset": self.routing_preset,
                      "autonomous_multi_model": AUTONOMOUS_MULTI_MODEL_ENABLED})
            elif values[0] == "smart" and len(values) <= 2:
                preset = values[1] if len(values) == 2 else self.routing_preset
                if preset not in ROUTING_PRESETS:
                    raise ValueError("Smart Mode preset must be balanced, economy, or quality")
                self.routing_mode, self.routing_preset = "smart", preset
                show({"mode": self.routing_mode, "preset": self.routing_preset,
                      "autonomous_multi_model": AUTONOMOUS_MULTI_MODEL_ENABLED})
            else:
                raise ValueError("Usage: /mode [manual|smart [balanced|economy|quality]]")
        elif command == "/route":
            cfg = provider_settings(self.state)
            allowed_oc = tuple(cfg.get("allowed_opencode_providers") or (["opencode"] if cfg.get("opencode_provider") == "opencode" else []))
            prompt_text = " ".join(values) if values else "hi"
            show(preview_route(
                prompt_text, state=self.state, project=self.project,
                mode=self.routing_mode, preset=self.routing_preset,
                enabled_backends=cfg["enabled"], manual_backend=self.backend,
                manual_model=self.model, manual_effort=self.effort,
                allowed_opencode_providers=allowed_oc, execution_qualified=True,
            ))
        elif command == "/capabilities" and len(values) <= 1:
            cfg = provider_settings(self.state)
            allowed_oc = tuple(cfg.get("allowed_opencode_providers") or (["opencode"] if cfg.get("opencode_provider") == "opencode" else []))
            show(capabilities_payload(
                state=self.state, project=self.project,
                backend=values[0] if values else None, allowed_opencode_providers=allowed_oc,
            ))
        elif command == "/quota" and not values:
            cfg = provider_settings(self.state)
            allowed_oc = tuple(cfg.get("allowed_opencode_providers") or (["opencode"] if cfg.get("opencode_provider") == "opencode" else []))
            show(quota_payload(state=self.state, project=self.project, allowed_opencode_providers=allowed_oc))
        elif command in {"/feedback", "/learn"}:
            argv = ["runs", "feedback", *values] if command == "/feedback" else ["learn", *(values or ["list"])]
            parsed = parser().parse_args(["--state", str(self.state.root), "--project", self.project, *argv])
            show(dispatch(parsed))
        else:
            raise ValueError("Unknown or incomplete slash command. See /help.")
        return True

    def task(self, task, *, edit_paths=None):
        showed = False

        def event(row):
            nonlocal showed
            if row.get("type") == "message":
                print(terminal_text(row["text"]), end="" if row.get("delta") else "\n", flush=True)
                showed = True
            elif row.get("type") in {"progress", "tool"}:
                name = terminal_text(row["name"])
                print(f"[{name}{' failed' if row.get('failed') else ''}]", flush=True)

        backend, model, effort = self.backend, self.model, self.effort
        strict = self.routing_mode == "smart"
        if strict:
            decision = select_execution_route(task, state=self.state, project=self.project, preset=self.routing_preset)
            backend, model, effort = decision.backend, decision.model, decision.effort
            print(decision.reason, flush=True)
        result = run_turn(self.state, self.project, task, backend=backend, model=model, effort=effort,
                          workspace=self.workspace, session=self.session, on_event=event, edit_paths=edit_paths,
                          background_discovery=True, require_persistent=backend == "codex",
                          persistent_codex=self._persistent_codex if backend == "codex" else None)
        self.session = result["aethel_session_id"]
        if showed:
            print()
        elif result.get("answer"):
            print(terminal_text(result["answer"]))
        if "review" in result:
            print(result["review"])
        show({key: result[key] for key in ("id", "status", "aethel_session_id", "error") if key in result})


def interactive(state, project, workspace=None, backend="codex", session=None, *, plain=False):
    if session:
        workspace = Sessions(state, project).get(session)["workspace"]
    if not plain:
        try:
            from .tui import AethelApp

            app = AethelApp(state, project, workspace, backend=backend, session=session)
            return int(app.run() or 0)
        except ImportError:
            pass
    console = Terminal(state, project, workspace, backend=backend)
    console.session = session
    print("Aethel · /help for commands · Ctrl+C cancels a running turn", flush=True)
    try:
        while True:
            try:
                label = "opencode (unavailable)" if console.backend == "opencode" else console.backend
                line = input(f"{console.project}/{label}> ").strip()
                if line.startswith("/"):
                    if not console.slash(line):
                        return 0
                elif line:
                    console.task(line)
            except EOFError:
                return 0
            except KeyboardInterrupt:
                print("Cancelled by user.")
            except SystemExit:
                continue
            except (OSError, ValueError, RuntimeError) as error:
                print(f"Aethel: {terminal_text(str(error))}", flush=True)
    finally:
        console.close()
