"""Terminal-native Textual + Rich UI inspired by Pi minimalism and OpenCode interaction."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from rich.markdown import Markdown as RichMarkdown
from rich.table import Table
from rich.text import Text
from textual import events, work
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.command import Hit, Hits, Provider
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Input, Label, ListItem, ListView, OptionList, Rule, Static, TextArea
from textual.widgets.option_list import Option

from . import clipboard as os_clipboard
from . import provider_cache
from .agent_events import terminal_text
from .agent_service import _backend_ready, _opencode_allowed, run_turn, settings
from .backends import BACKENDS, BLOCKERS, NativeCLI
from .codex import VERIFIED_DEFAULT_MODEL
from .context import catalog as skills_catalog
from .learning import Learning, Thresholds
from .registry import Registry
from .runtime import project_id
from .sessions import Sessions
from .wsl_backends import backend_proof_ready
from .wsl_codex import PersistentWslCodex, proof_ready

SLASH_COMMANDS: list[tuple[str, str, str]] = [
    ("/perf", "[run id]", "show monotonic timing measurements"),
    ("/prewarm", "", "initialize the Codex worker without starting a turn"),
    ("/models", "[id]", "Search and select model (or /model)"),
    ("/model", "[id]", "Select exact model ID or open picker"),
    ("/provider", "[backend]", "Switch backend (codex, antigravity, opencode)"),
    ("/reasoning", "[effort]", "Select supported reasoning effort"),
    ("/mode", "[manual|smart [preset]]", "Set manual or Smart routing (balanced/economy/quality)"),
    ("/route", "[prompt]", "Preview offline Smart/Manual routing decision"),
    ("/capabilities", "[backend]", "Inspect cached capabilities, modalities, and provenance"),
    ("/quota", "", "Inspect opaque account quota groups and unknown balances"),
    ("/edit", "FILES -- TASK", "Ask Codex for a Python or JSON diff"),
    ("/diff", "", "Review pending changes"),
    ("/apply", "DIGEST", "Approve the reviewed changes"),
    ("/rollback", "DIGEST", "Approve the inverse changes"),
    ("/test", "", "Run isolated Python unittest discovery"),
    ("/rename", "NAME", "Rename the active session"),
    ("/sessions", "", "Browse and resume portable sessions"),
    ("/resume", "SESSION_ID", "Continue from local portable session"),
    ("/new", "", "Start a fresh portable session"),
    ("/compact", "", "Keep only latest turn + objective in handoffs"),
    ("/handoff", "[SESSION_ID]", "Inspect bounded portable continuation context"),
    ("/editor", "", "Compose prompt in external $EDITOR / $VISUAL"),
    ("/theme", "[dark|light]", "Switch terminal-native theme"),
    ("/sidebar", "", "Toggle optional session rail (hidden by default)"),
    ("/project", "NAME [DIR]", "Switch project and workspace directory"),
    ("/status", "", "Show workspace, auth, adapter, and boundary status"),
    ("/memory", "[query]", "Search or list project-scoped memory"),
    ("/skills", "", "List registered skills and keywords"),
    ("/learn", "[list|inspect ID]", "Inspect learning evidence and recommendations"),
    ("/feedback", "RUN_ID VERDICT ...", "Record user feedback on a completed run"),
    ("/clear", "", "Clear transcript display (keeps SQLite history)"),
    ("/help", "", "Show commands and keyboard shortcuts"),
    ("/exit", "", "Exit Aethel"),
]

AVAILABILITY_TAG = {
    "prior_live_verification": ("verified", "green"),
    "live_verified": ("verified", "green"),
    "account_available": ("account", "cyan"),
    "subscription_authorized": ("subscription", "green"),
    "subscription_unselected": ("unselected", "yellow"),
    "isolated_login_blocked_same_uid": ("cred-blocked", "yellow"),
    "host_account_discovered": ("host-cli", "yellow"),
    "cli_inventory": ("host-cli", "yellow"),
    "free_catalog": ("free", "cyan"),
    "metered_api_approved": ("api-approved", "yellow"),
    "metered_api_unapproved": ("api-unapproved", "red"),
    "catalog_only": ("catalog", "dim"),
}


def _availability_tag(row: dict[str, Any]) -> tuple[str, str]:
    avail = row.get("availability", "catalog_only")
    return AVAILABILITY_TAG.get(avail, (avail, "dim"))


def _backend_live(name: str, config: dict[str, Any] | None = None) -> bool:
    """Fast, non-blocking check using proof files + cached/config auth metadata only."""
    if name == "codex":
        return proof_ready()
    if name == "antigravity":
        if not _fast_ui_proof_exists("antigravity"):
            return False
    if not backend_proof_ready(name):
        return False
    cached = provider_cache.peek_status(name)
    if cached and cached.get("live_enabled") is True:
        return True
    if name == "opencode":
        cfg = config or {}
        allowed = set(cfg.get("allowed_opencode_providers") or [])
        if cfg.get("opencode_provider"):
            allowed.add(cfg["opencode_provider"])
        return "opencode" in allowed
    return False


def _backend_status_snapshot(name: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Instant (<5ms) provider status snapshot from memory/disk cache + local proof."""
    cached = provider_cache.peek_status(name)
    if cached:
        if name == "antigravity" and cached.get("live_enabled") and not _fast_ui_proof_exists("antigravity"):
            cached = {**cached, "live_enabled": False, "blocker": BLOCKERS["antigravity"]}
        return cached
    proof_ok = _fast_ui_proof_exists(name)
    live = True if (name == "codex" and proof_ok) else (
        proof_ok and name == "opencode" and "opencode" in (config or {}).get("allowed_opencode_providers", [])
    )
    return {
        "backend": name,
        "installed": True,
        "linux_isolated_installed": proof_ok,
        "version": {"codex": "0.177.1", "antigravity": "1.5.29", "opencode": "1.19.6"}.get(name),
        "model_provider": {"codex": "openai", "antigravity": "google", "opencode": "selected_per_model"}[name],
        "default_quota_group": {"codex": "chatgpt", "antigravity": "google-antigravity", "opencode": "unassigned"}[name],
        "wsl_auth_status": "unchecked",
        "live_enabled": live,
        "blocker": None if live else (
            BLOCKERS.get(name) if (name == "antigravity" or not proof_ok) else "Checking WSL readiness…"
        ),
        "cached": False,
        "stale": True,
    }


def _fast_ui_proof_exists(name: str) -> bool:
    """Fast file check for UI chrome only; execution always validates full SHA-256 proofs."""
    from .context import ROOT

    path = ROOT / ".aethel" / "security" / f"wsl-{name}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("status") != "verified":
            return False
        if name == "antigravity":
            return ((data.get("checks") or {}).get("same_uid_credential_isolation") or {}).get("verified") is True
        return True
    except (OSError, ValueError):
        return False


def _format_tokens(usage: dict[str, Any] | None) -> str:
    if not usage:
        return ""
    parts = []
    if "input_tokens" in usage:
        parts.append(f"{usage['input_tokens']:,} in")
    if "cached_input_tokens" in usage:
        parts.append(f"{usage['cached_input_tokens']:,} cached")
    if "cache_read_tokens" in usage:
        parts.append(f"{usage['cache_read_tokens']:,} cached")
    if "output_tokens" in usage:
        parts.append(f"{usage['output_tokens']:,} out")
    return " · ".join(parts)


class AethelCommands(Provider):
    """Command palette provider for Aethel keyboard actions."""

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        app: AethelApp = self.app  # type: ignore[assignment]
        actions = [
            ("Select Model (F3 / ^x m)", app.action_pick_model, "Search discovered models and verification metadata"),
            ("Switch Provider (F2 / ^x p)", app.action_pick_provider, "Choose codex, antigravity, or opencode"),
            ("Select Reasoning Effort (F4 / ^t)", app.action_pick_reasoning, "Choose reasoning effort for active model"),
            ("Browse Sessions (F5 / ^x l)", app.action_browse_sessions, "Resume, compact, or inspect portable handoffs"),
            ("New Session (^n / ^x n)", app.action_new_session, "Clear active session pointer"),
            ("Compact Session (^x c)", app.action_compact_session, "Trim future handoffs to latest turn"),
            ("Inspect Handoff (^x h)", app.action_show_handoff, "Preview bounded portable handoff JSON"),
            ("Open External Editor (^g / ^x e)", app.action_external_editor, "Edit prompt in $VISUAL or $EDITOR"),
            ("Toggle Tool Details (^o)", app.action_toggle_tool_details, "Expand or collapse tool activity lines"),
            ("Toggle ANSI Dark/Light Theme (^x t)", app.action_toggle_theme, "Switch between ansi-dark and ansi-light"),
            ("Toggle Optional Sidebar", app.action_toggle_sidebar, "Show or hide optional session rail"),
            ("Show Status", app.action_show_status, "Show project, workspace, auth, and adapter status"),
            ("Refresh Model Discovery", app.action_refresh_models, "Re-query native CLI catalog"),
            ("Project Memory", app.action_show_memory, "List recent verified and unverified memory"),
            ("Registered Skills", app.action_show_skills, "List skills and routing keywords"),
            ("Learning Recommendations", app.action_show_learn, "Review evidence-driven suggestions"),
            ("Cancel Active Turn (^c)", app.action_cancel_turn, "Stop the running agent turn"),
            ("Clear Transcript", app.action_clear_transcript, "Clear visible transcript without deleting history"),
            ("Quit Aethel (^q)", app.action_quit_app, "Exit interactive terminal"),
        ]
        for label, callback, help_text in actions:
            score = matcher.match(label)
            if score > 0:
                yield Hit(score, matcher.highlight(label), callback, help=help_text)


class UserEntry(Static):
    """Minimal borderless user prompt line in transcript."""

    def __init__(self, prompt: str) -> None:
        text = Text()
        text.append("› ", style="bold cyan")
        text.append(prompt)
        super().__init__(text, classes="entry-user")


class AssistantEntry(Vertical):
    """Borderless streaming Markdown + inline tool activity block."""

    def __init__(self, *, initial_text: str = "", initial_status: str = "streaming",
                 usage: dict[str, Any] | None = None, duration: float | None = None,
                 error: str | None = None, show_details: bool = False,
                 backend: str | None = None, model: str | None = None) -> None:
        super().__init__(classes="entry-assistant")
        self._text = initial_text
        self._status = initial_status.lower()
        self._activity: list[tuple[str, bool, str]] = []
        self._show_details = show_details
        self._backend = backend
        self._model = model
        self._first_visible_at: float | None = None
        self._last_render_at = 0.0
        self._pending_render = False
        self._mount_flush_pending = False
        self._follow_position: float | None = None
        self._footer = []
        if self._status != "streaming":
            self._build_footer(usage=usage, duration=duration, error=error)

    def _build_footer(self, *, usage: dict[str, Any] | None = None, duration: float | None = None,
                      error: str | None = None) -> None:
        parts = []
        if self._backend:
            label = f"{self._backend}" + (f" · {self._model}" if self._model else "")
            parts.append((label, "dim"))
        if self._status == "cancelled":
            parts.append(("! cancelled", "yellow"))
        elif self._status == "blocked":
            parts.append((f"! blocked: {error or 'backend not verified'}", "yellow"))
        elif self._status not in ("completed", "streaming") or error:
            parts.append((f"✗ {error or self._status}", "red"))
        tok = _format_tokens(usage)
        if tok:
            parts.append((tok, "dim"))
        if duration is not None and self._status == "completed":
            parts.append((f"{duration:.2f}s", "dim"))
        self._footer = parts

    def compose(self) -> ComposeResult:
        yield Static("", id="entry-tools", classes="entry-tools")
        yield Static(RichMarkdown(self._text) if self._text else Text("…", style="dim"), id="entry-body", classes="entry-body")
        yield Static("", id="entry-foot", classes="entry-foot")

    def on_mount(self) -> None:
        self._render_tools()
        self._render_footer()
        if self._mount_flush_pending:
            self.call_after_refresh(self._flush_after_mount)

    def _render_tools(self) -> None:
        if not self.is_mounted:
            return
        widget = self.query_one("#entry-tools", Static)
        widget.display = bool(self._activity)
        if not self._activity:
            return
        text = Text()
        visible = self._activity if self._show_details else self._activity[-6:]
        if not self._show_details and len(self._activity) > 6:
            text.append(f"  · {len(self._activity) - 6} earlier steps (ctrl+o to expand)\n", style="dim")
        for idx, (label, failed, detail) in enumerate(visible):
            if idx:
                text.append("\n")
            text.append("  ✗ " if failed else "  · ", style="red" if failed else "dim")
            text.append(label, style="red" if failed else "dim")
            if self._show_details and detail:
                text.append(f" — {detail}", style="dim")
        widget.update(text)

    def _render_footer(self) -> None:
        if not self.is_mounted:
            return
        widget = self.query_one("#entry-foot", Static)
        widget.display = bool(self._footer)
        if not self._footer:
            return
        text = Text("  ")
        for idx, (segment, style) in enumerate(self._footer):
            if idx:
                text.append("  ·  ", style="dim")
            text.append(segment, style=style)
        widget.update(text)

    def set_show_details(self, show: bool) -> None:
        self._show_details = show
        self._render_tools()

    def add_activity(self, label: str, *, failed: bool = False, detail: str = "") -> None:
        self._activity.append((label, failed, detail))
        self._render_tools()

    def _mark_text_visible(self, body: Static) -> None:
        if self._first_visible_at is None and body.is_mounted and self.screen.can_view_partial(body):
            self._first_visible_at = time.monotonic()

    def _flush_markdown(self) -> None:
        self._pending_render = False
        body = self.query_one("#entry-body", Static) if self.is_mounted else None
        if body is None or not body.is_mounted:
            # A final-only response can arrive while the initial children are mounting.
            self._mount_flush_pending = True
            self.call_after_refresh(self._flush_after_mount)
            return
        self._mount_flush_pending = False
        self._last_render_at = time.monotonic()
        transcript = self.parent
        follow = isinstance(transcript, VerticalScroll) and (
            self._follow_position is None or transcript.scroll_y >= self._follow_position - 1
        )
        body.display = bool(self._text) or self._status == "streaming"
        body.content = RichMarkdown(self._text) if self._text else Text("…", style="dim")
        if follow:
            self.call_after_refresh(self._follow_response_tail, transcript, body, bool(self._text))
        elif self._text and self._first_visible_at is None:
            self.call_after_refresh(self._mark_text_visible, body)

    def _flush_after_mount(self) -> None:
        if self._mount_flush_pending and self.is_mounted and self.query_one("#entry-body", Static).is_mounted:
            self._flush_markdown()

    def _follow_response_tail(self, transcript: VerticalScroll, body: Static, has_text: bool) -> None:
        if not self.is_mounted:
            return
        transcript.scroll_end(animate=False, immediate=True)
        self._follow_position = transcript.max_scroll_y
        if has_text and self._first_visible_at is None:
            self.call_after_refresh(self._mark_text_visible, body)

    def _timer_flush_markdown(self) -> None:
        if self._status != "streaming" or not self._pending_render:
            return
        self._flush_markdown()

    def set_markdown(self, content: str, *, append: bool = False) -> None:
        if append and self._text:
            self._text = f"{self._text}\n{content}" if not self._text.endswith("\n") else f"{self._text}{content}"
        else:
            self._text = content
        self._schedule_markdown()

    def _schedule_markdown(self) -> None:
        if time.monotonic() - self._last_render_at >= 0.035:
            self._flush_markdown()
        elif not self._pending_render:
            self._pending_render = True
            self.set_timer(0.035, self._timer_flush_markdown)

    def append_delta(self, chunk: str, full_text: str | None = None) -> None:
        if full_text is not None:
            self._text = full_text
        elif chunk:
            self._text = f"{self._text}{chunk}"
        self._schedule_markdown()

    def finish(self, *, status: str, usage: dict[str, Any] | None = None,
               duration: float | None = None, error: str | None = None,
               final_text: str | None = None) -> None:
        self._status = status.lower()
        if final_text:
            self._text = final_text
        self._build_footer(usage=usage, duration=duration, error=error)
        self._flush_markdown()
        self._render_footer()


class SystemEntry(Static):
    """Quiet inline system notice or structured local output."""

    def __init__(self, renderable: Any, *, tone: str = "dim") -> None:
        super().__init__(renderable, classes=f"entry-system tone-{tone}", markup=False)


class PromptComposer(TextArea):
    """Borderless multiline composer with native OS clipboard & standard keybindings."""

    BINDINGS = [
        Binding("ctrl+a", "select_all", "Select All", show=False),
        Binding("ctrl+c,ctrl+shift+c,super+c", "copy", "Copy", show=False),
        Binding("ctrl+x,super+x", "cut", "Cut", show=False),
        Binding("ctrl+v,ctrl+shift+v,super+v", "paste", "Paste", show=False),
    ]

    class Submitted(Message):
        def __init__(self, text: str) -> None:
            super().__init__()
            self.text = text

    class SlashChanged(Message):
        def __init__(self, query: str | None) -> None:
            super().__init__()
            self.query = query

    class AutocompleteNav(Message):
        def __init__(self, key: str) -> None:
            super().__init__()
            self.key = key

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._history: list[str] = []
        self._history_index: int = -1
        self._autocomplete_active = False

    def set_autocomplete_active(self, active: bool) -> None:
        self._autocomplete_active = active

    def record_history(self, text: str) -> None:
        clean = text.strip()
        if clean and (not self._history or self._history[-1] != clean):
            self._history.append(clean)
        self._history_index = -1

    def action_copy(self) -> None:
        selected = self.selected_text
        if not selected:
            raise SkipAction()
        self.app.copy_to_clipboard(selected)

    def action_cut(self) -> None:
        if self.read_only or not self.selected_text:
            # Leave Ctrl+X available for leader chords when no selection exists.
            raise SkipAction()
        start, end = self.selection
        edit_result = self._delete_via_keyboard(start, end)
        if edit_result is not None:
            self.app.copy_to_clipboard(edit_result.replaced_text)

    def action_paste(self) -> None:
        if self.read_only:
            return
        os_text = os_clipboard.read_text()
        payload = os_text if os_text is not None else self.app.clipboard
        if not payload:
            return
        if result := self._replace_via_keyboard(payload, *self.selection):
            self.move_cursor(result.end_location)

    async def _on_key(self, event: events.Key) -> None:
        if event.key == "enter":
            event.prevent_default()
            event.stop()
            if self._autocomplete_active:
                self.post_message(self.AutocompleteNav("enter"))
                return
            value = self.text.strip()
            if value:
                self.record_history(value)
                self.text = ""
                self.post_message(self.SlashChanged(None))
                self.post_message(self.Submitted(value))
            return
        if event.key in ("shift+enter", "ctrl+j"):
            event.prevent_default()
            event.stop()
            self.insert("\n")
            return
        if self._autocomplete_active and event.key in ("up", "down", "tab", "escape"):
            event.prevent_default()
            event.stop()
            self.post_message(self.AutocompleteNav(event.key))
            return
        if event.key == "up" and self.cursor_location[0] == 0 and self._history:
            event.prevent_default()
            event.stop()
            if self._history_index == -1:
                self._history_index = len(self._history) - 1
            elif self._history_index > 0:
                self._history_index -= 1
            self.text = self._history[self._history_index]
            return
        if event.key == "down" and self.cursor_location[0] >= self.document.line_count - 1 and self._history_index != -1:
            event.prevent_default()
            event.stop()
            if self._history_index < len(self._history) - 1:
                self._history_index += 1
                self.text = self._history[self._history_index]
            else:
                self._history_index = -1
                self.text = ""
            return
        await super()._on_key(event)

    def on_text_area_changed(self, _event: TextArea.Changed) -> None:
        raw = self.text
        lines = raw.splitlines() or [""]
        if raw.startswith("/") and len(lines) == 1 and " " not in raw:
            self.post_message(self.SlashChanged(raw))
        else:
            self.post_message(self.SlashChanged(None))


class SlashAutocomplete(OptionList):
    """Compact OpenCode-style slash menu anchored above the composer."""

    def filter_commands(self, prefix: str) -> int:
        self.clear_options()
        query = prefix.lower()
        matches = [item for item in SLASH_COMMANDS if item[0].startswith(query) or query[1:] in item[0]]
        batch = []
        for cmd, args, desc in matches[:8]:
            label = Text(no_wrap=True, overflow="ellipsis")
            label.append(f"{cmd:<12}", style="bold cyan")
            if args:
                label.append(f" {args:<13}", style="yellow")
            else:
                label.append(" " * 14)
            label.append(desc, style="dim")
            batch.append(Option(label, id=cmd))
        if batch:
            self.add_options(batch)
            self.highlighted = 0
        return len(matches)


class SessionSidebar(Vertical):
    """Optional session rail — hidden by default per terminal-native layout."""

    class SessionAction(Message):
        def __init__(self, action: str, session_id: str | None = None) -> None:
            super().__init__()
            self.action = action
            self.session_id = session_id

    def compose(self) -> ComposeResult:
        yield Label("sessions", classes="sidebar-title")
        yield ListView(id="sidebar-list", classes="sidebar-list")

    def refresh_sessions(self, sessions: list[dict[str, Any]], active_id: str | None) -> None:
        view = self.query_one("#sidebar-list", ListView)
        view.clear()
        self._session_ids: list[str] = []
        for row in sessions[:30]:
            sid = row["id"]
            self._session_ids.append(sid)
            snippet = (row.get("name") or row.get("objective") or "").replace("\n", " ")[:24]
            label = Text(no_wrap=True, overflow="ellipsis")
            label.append("● " if sid == active_id else "  ", style="green" if sid == active_id else "dim")
            label.append(f"{sid[:8]} {snippet}", style="bold" if sid == active_id else "dim")
            view.append(ListItem(Label(label)))

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        index = event.list_view.index
        if index is not None and 0 <= index < len(getattr(self, "_session_ids", [])):
            self.post_message(self.SessionAction("resume", self._session_ids[index]))


class _CompactOverlay(ModalScreen[Any]):
    """Shared keyboard-first overlay shell without large buttons or nested boxes."""

    BINDINGS = [
        Binding("escape", "dismiss_none", "Close"),
        Binding("f1", "toggle_details", "Details"),
        Binding("alt+d", "toggle_details", "Details"),
        Binding("ctrl+v,ctrl+shift+v", "paste_search", "Paste", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._details_visible = False

    def action_dismiss_none(self) -> None:
        self.dismiss(None)

    def action_paste_search(self) -> None:
        focused = self.focused
        if isinstance(focused, Input):
            text = os_clipboard.read_text()
            if text is None:
                text = self.app.clipboard
            if text:
                focused.insert_text_at_cursor(text.replace("\n", " "))

    def action_toggle_details(self) -> None:
        self._details_visible = not self._details_visible
        detail = self.query_one("#overlay-detail", Static)
        detail.display = self._details_visible

    def _move_highlight(self, list_id: str, key: str) -> None:
        options = self.query_one(f"#{list_id}", OptionList)
        if options.option_count:
            cur = options.highlighted or 0
            options.highlighted = min(options.option_count - 1, cur + 1) if key == "down" else max(0, cur - 1)


class ProviderPickerModal(_CompactOverlay):
    """Instant cached searchable provider selector with non-blocking refresh."""

    def __init__(self, current_backend: str, config: dict[str, Any] | None = None) -> None:
        super().__init__()
        self._current = current_backend
        self._config = config or {}
        self._rows: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []

    def compose(self) -> ComposeResult:
        with Vertical(classes="overlay-box"):
            yield Static("providers", id="overlay-title", classes="overlay-title")
            yield Input(placeholder="filter providers…", id="overlay-search", classes="overlay-search")
            yield OptionList(id="overlay-options", classes="overlay-options")
            yield Static("", id="overlay-detail", classes="overlay-detail")
            yield Static("enter select · f1 details · esc close", classes="overlay-hint")

    def on_mount(self) -> None:
        self.query_one("#overlay-detail", Static).display = False
        self.query_one("#overlay-search", Input).focus()
        # Instant synchronous render from local cache + proof files (<20ms).
        seed_rows = [{"cap": _backend_status_snapshot(name, self._config), "usage": None} for name in BACKENDS]
        self._set_rows(seed_rows)
        self.query_one("#overlay-title", Static).update("providers (refreshing…)")
        self._load_providers()

    def _load_providers(self) -> None:
        app = self.app

        def worker():
            try:
                from .wsl_backends import wsl_batch_auth

                batch = wsl_batch_auth()
                def fetch():
                    return [
                        {"cap": NativeCLI(name).capabilities(include_wsl_auth=True, config=self._config, wsl_auth_hint=batch.get(name)), "usage": None}
                        for name in BACKENDS
                    ]

                rows = provider_cache.single_flight("providers:picker", fetch)
            except Exception:
                return
            if self.is_mounted and app.is_running:
                try:
                    app.call_from_thread(self._apply_live_rows, rows)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_live_rows(self, rows: list[dict[str, Any]]) -> None:
        if not self.is_attached or not self.is_mounted or not self.query("#overlay-title"):
            return
        self.query_one("#overlay-title", Static).update("providers")
        self._set_rows(rows)

    def _set_rows(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self._apply_filter(self.query_one("#overlay-search", Input).value)

    def _apply_filter(self, query: str) -> None:
        q = query.strip().lower()
        options = self.query_one("#overlay-options", OptionList)
        options.clear_options()
        self._filtered = [
            row for row in self._rows
            if not q or q in row["cap"]["backend"].lower() or q in row["cap"]["model_provider"].lower()
        ]
        highlight_idx = 0
        batch: list[Option] = []
        for idx, row in enumerate(self._filtered):
            cap = row["cap"]
            name = cap["backend"]
            if name == self._current:
                highlight_idx = idx
            live = cap["live_enabled"]
            auth_label = cap.get("wsl_auth_status") or cap.get("billing_classification") or "unknown"
            line = Text(no_wrap=True, overflow="ellipsis")
            line.append("● " if name == self._current else "  ", style="cyan")
            line.append(f"{name:<12}", style="bold")
            line.append(f" {'ready' if live else 'blocked':<8}", style="green" if live else "yellow")
            line.append(f" v{cap.get('version') or '?'} · {auth_label}", style="dim")
            batch.append(Option(line, id=name))
        if batch:
            options.add_options(batch)
            options.highlighted = highlight_idx
            self._update_detail(self._filtered[highlight_idx])

    def _update_detail(self, row: dict[str, Any]) -> None:
        cap, usage = row["cap"], row.get("usage")
        lines = [f"{cap['backend']} ({cap['model_provider']}, quota:{cap['default_quota_group']})"]
        if cap.get("selected_account"):
            lines.append(f"account: {cap['selected_account']}")
        if cap.get("blocker"):
            lines.append(cap["blocker"])
        if usage and usage.get("summary"):
            lines.append(usage["summary"].replace("\n", " | "))
        self.query_one("#overlay-detail", Static).update("\n".join(lines))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "overlay-search":
            self._apply_filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        options = self.query_one("#overlay-options", OptionList)
        if options.highlighted is not None and 0 <= options.highlighted < len(self._filtered):
            self.dismiss(self._filtered[options.highlighted]["cap"]["backend"])

    def on_key(self, event: events.Key) -> None:
        if event.key in ("down", "up"):
            self._move_highlight("overlay-options", event.key)
            event.stop()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if 0 <= event.option_index < len(self._filtered):
            self._update_detail(self._filtered[event.option_index])

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self.dismiss(str(event.option.id))


class ModelPickerModal(_CompactOverlay):
    """Compact searchable model overlay scalable to hundreds of OpenCode models."""

    BINDINGS = [
        *_CompactOverlay.BINDINGS,
        Binding("ctrl+r", "refresh_catalog", "Refresh"),
    ]

    def __init__(self, backend: str, current_model: str | None, allowed_oc: list[str],
                 inventory_cache: dict[str, dict[str, Any]]) -> None:
        super().__init__()
        self._backend = backend
        self._current = current_model
        self._allowed_oc = allowed_oc
        self._inventory_cache = inventory_cache
        self._models: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._source_note = ""

    def compose(self) -> ComposeResult:
        with Vertical(classes="overlay-box overlay-wide"):
            yield Static(f"models · {self._backend}", id="overlay-title", classes="overlay-title")
            yield Input(placeholder="filter models by id, availability, or provider…", id="overlay-search", classes="overlay-search")
            yield OptionList(id="overlay-options", classes="overlay-options")
            yield Static("", id="overlay-detail", classes="overlay-detail")
            yield Static("enter select · f1 details · ^r refresh · esc close", classes="overlay-hint")

    def on_mount(self) -> None:
        self.query_one("#overlay-detail", Static).display = False
        self.query_one("#overlay-search", Input).focus()
        cached = self._inventory_cache.get(self._backend) or provider_cache.get_cached_models(
            self._backend, tuple(self._allowed_oc)
        )
        if cached:
            self._inventory_cache[self._backend] = cached
            self._apply_inventory(cached)
        else:
            self.query_one("#overlay-title", Static).update(f"models · {self._backend} (loading…)")
            self._load_models(refresh=False)

    def _load_models(self, *, refresh: bool) -> None:
        app = self.app

        def worker():
            try:
                inv = NativeCLI(self._backend).models(
                    detailed=True, refresh=refresh, use_cache=not refresh,
                    allowed_opencode_providers=self._allowed_oc,
                )
            except Exception:
                return
            self._inventory_cache[self._backend] = inv
            if self.is_mounted and app.is_running:
                try:
                    app.call_from_thread(self._apply_inventory, inv)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_inventory(self, inv: dict[str, Any]) -> None:
        if not self.is_attached:
            return
        self._models = inv.get("models", [])
        src = inv.get("source", "unknown")
        cached = " cached" if inv.get("cached") else ""
        self._source_note = f"{src}{cached}"
        self.query_one("#overlay-title", Static).update(f"models · {self._backend} ({len(self._models)} · {self._source_note})")
        self._apply_filter(self.query_one("#overlay-search", Input).value)

    def _apply_filter(self, query: str) -> None:
        q = query.strip().lower()
        options = self.query_one("#overlay-options", OptionList)
        options.clear_options()
        self._filtered = [
            row for row in self._models
            if not q
            or q in row.get("id", "").lower()
            or q in row.get("name", "").lower()
            or q in row.get("availability", "").lower()
            or q in row.get("provider_id", "").lower()
        ]
        highlight_idx = 0
        batch = []
        for idx, row in enumerate(self._filtered):
            mid = row["id"]
            if mid == self._current:
                highlight_idx = idx
            tag, color = _availability_tag(row)
            effs = row.get("efforts") or []
            eff_str = f"{effs[0]}..{effs[-1]}" if len(effs) > 2 else ",".join(effs)
            line = Text(no_wrap=True, overflow="ellipsis")
            line.append("● " if mid == self._current else "  ", style="cyan")
            line.append(f"{mid:<30}", style="bold" if mid == self._current else "")
            line.append(f" [{tag}]", style=color)
            if eff_str:
                line.append(f"  {eff_str}", style="dim")
            batch.append(Option(line, id=mid))
        if batch:
            options.add_options(batch)
            options.highlighted = highlight_idx
            self._update_detail(self._filtered[highlight_idx])

    def _update_detail(self, row: dict[str, Any]) -> None:
        tag, _ = _availability_tag(row)
        efforts = ", ".join(row.get("efforts") or []) or "none"
        lines = [f"{row['id']} [{tag} / {row.get('availability')}] · efforts: {efforts}"]
        if row.get("description"):
            lines.append(row["description"])
        if row.get("blocker"):
            lines.append(row["blocker"])
        self.query_one("#overlay-detail", Static).update("\n".join(lines))

    def action_refresh_catalog(self) -> None:
        self.query_one("#overlay-title", Static).update(f"models · {self._backend} (refreshing…)")
        self._load_models(refresh=True)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "overlay-search":
            self._apply_filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        options = self.query_one("#overlay-options", OptionList)
        idx = options.highlighted if options.highlighted is not None else 0
        if 0 <= idx < len(self._filtered):
            self.dismiss(self._filtered[idx])

    def on_key(self, event: events.Key) -> None:
        if event.key in ("down", "up"):
            self._move_highlight("overlay-options", event.key)
            event.stop()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if 0 <= event.option_index < len(self._filtered):
            self._update_detail(self._filtered[event.option_index])

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if 0 <= event.option_index < len(self._filtered):
            self.dismiss(self._filtered[event.option_index])


class ReasoningPickerModal(_CompactOverlay):
    """Compact reasoning effort overlay scoped to active model capabilities."""

    def __init__(self, model_row: dict[str, Any], current_effort: str | None) -> None:
        super().__init__()
        self._model = model_row
        self._current = current_effort
        self._efforts: list[str] = list(model_row.get("efforts") or [])

    def compose(self) -> ComposeResult:
        with Vertical(classes="overlay-box"):
            yield Static(f"reasoning · {self._model.get('id')}", id="overlay-title", classes="overlay-title")
            yield OptionList(id="overlay-options", classes="overlay-options")
            yield Static("", id="overlay-detail", classes="overlay-detail")
            yield Static("enter select · esc close", classes="overlay-hint")

    def on_mount(self) -> None:
        self.query_one("#overlay-detail", Static).display = False
        options = self.query_one("#overlay-options", OptionList)
        default_eff = self._model.get("default_effort")
        verified = set(self._model.get("verified_efforts") or [])
        if not self._efforts:
            options.add_option(Option(Text("no configurable reasoning efforts", style="dim"), disabled=True))
            return
        highlight_idx = 0
        for idx, eff in enumerate(self._efforts):
            if eff == self._current:
                highlight_idx = idx
            line = Text(no_wrap=True)
            line.append("● " if eff == self._current else "  ", style="cyan")
            line.append(f"{eff:<14}", style="bold" if eff == self._current else "")
            if eff in verified:
                line.append(" verified", style="green")
            if eff == default_eff:
                line.append(" default", style="dim")
            options.add_option(Option(line, id=eff))
        options.highlighted = highlight_idx
        options.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self.dismiss(str(event.option.id))


class SessionBrowserModal(_CompactOverlay):
    """Compact searchable session switcher with on-demand portable handoff preview."""

    BINDINGS = [
        *_CompactOverlay.BINDINGS,
        Binding("ctrl+k", "compact_selected", "Compact"),
        Binding("ctrl+n", "new_session", "New"),
    ]

    def __init__(self, sessions_mgr: Sessions, current_session: str | None, current_backend: str) -> None:
        super().__init__()
        self._mgr = sessions_mgr
        self._current_session = current_session
        self._current_backend = current_backend
        self._rows = sessions_mgr.list()
        self._filtered: list[dict[str, Any]] = []

    def compose(self) -> ComposeResult:
        with Vertical(classes="overlay-box overlay-wide"):
            yield Static("sessions (portable continuation)", id="overlay-title", classes="overlay-title")
            yield Input(placeholder="filter sessions…", id="overlay-search", classes="overlay-search")
            yield OptionList(id="overlay-options", classes="overlay-options")
            yield Static("", id="overlay-detail", classes="overlay-detail")
            yield Static("enter resume · f1 handoff · ^k compact · ^n new · esc close", classes="overlay-hint")

    def on_mount(self) -> None:
        self.query_one("#overlay-detail", Static).display = False
        self.query_one("#overlay-search", Input).focus()
        self._apply_filter("")

    def _apply_filter(self, query: str) -> None:
        q = query.strip().lower()
        options = self.query_one("#overlay-options", OptionList)
        options.clear_options()
        self._filtered = [
            row for row in self._rows
            if not q or q in row["id"].lower() or q in (row.get("name") or "").lower() or q in row["objective"].lower() or q in row["workspace"].lower()
        ]
        highlight_idx = 0
        for idx, row in enumerate(self._filtered):
            sid = row["id"]
            if sid == self._current_session:
                highlight_idx = idx
            turns = self._mgr.turns(sid, limit=1)
            last_backend = turns[-1].get("backend", "?") if turns else "new"
            line = Text(no_wrap=True, overflow="ellipsis")
            line.append("● " if sid == self._current_session else "  ", style="cyan")
            line.append(f"{sid[:8]} ", style="bold" if sid == self._current_session else "")
            line.append(f"[{last_backend}] ", style="dim")
            line.append(f"{Path(row['workspace']).name}: ", style="cyan")
            line.append((row.get("name") or row["objective"]).replace("\n", " "), style="dim")
            options.add_option(Option(line, id=sid))
        if self._filtered:
            options.highlighted = highlight_idx
            self._update_detail(self._filtered[highlight_idx]["id"])

    def _selected_id(self) -> str | None:
        options = self.query_one("#overlay-options", OptionList)
        if options.highlighted is not None and 0 <= options.highlighted < len(self._filtered):
            return self._filtered[options.highlighted]["id"]
        return None

    def _update_detail(self, sid: str) -> None:
        preview = self._mgr.handoff_preview(sid, target_backend=self._current_backend)
        self.query_one("#overlay-detail", Static).update(
            f"turns:{preview['total_turns']} · handoff:{preview['turns_included']} · "
            f"compacted:{preview['compacted']} · {preview['note']}"
        )

    def action_compact_selected(self) -> None:
        sid = self._selected_id()
        if sid:
            self._mgr.compact(sid)
            self._update_detail(sid)
            self._details_visible = True
            self.query_one("#overlay-detail", Static).display = True

    def action_new_session(self) -> None:
        self.dismiss(("new", ""))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "overlay-search":
            self._apply_filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        sid = self._selected_id()
        if sid:
            self.dismiss(("resume", sid))

    def on_key(self, event: events.Key) -> None:
        if event.key in ("down", "up"):
            self._move_highlight("overlay-options", event.key)
            event.stop()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if 0 <= event.option_index < len(self._filtered):
            self._update_detail(self._filtered[event.option_index]["id"])

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self.dismiss(("resume", str(event.option.id)))


class AethelApp(App[int]):
    """Terminal-native Aethel interactive UI (Pi minimalism + OpenCode interaction)."""

    TITLE = "aethel"
    COMMANDS = {AethelCommands}
    ENABLE_COMMAND_PALETTE = True

    CSS = """
    Screen {
        background: transparent;
    }
    #workspace-row {
        height: 1fr;
        background: transparent;
    }
    #session-sidebar {
        width: 28;
        background: transparent;
        border-right: solid $panel-lighten-1;
        padding: 0 1;
        display: none;
    }
    .sidebar-title {
        color: $text-muted;
        text-style: bold;
        padding: 0 0 1 0;
    }
    .sidebar-list {
        height: 1fr;
        background: transparent;
        border: none;
    }
    #main-pane {
        width: 1fr;
        height: 1fr;
        background: transparent;
    }
    #transcript {
        height: 1fr;
        padding: 0 1;
        background: transparent;
    }
    .entry-heading {
        height: auto;
        margin: 0 0 1 0;
    }
    .welcome-banner {
        height: auto;
        margin: 1 0 1 1;
    }
    .entry-user {
        height: auto;
        margin: 1 0 0 0;
    }
    .entry-assistant {
        height: auto;
        margin: 0 0 1 0;
    }
    .entry-tools {
        height: auto;
        margin: 0 0 0 0;
    }
    .entry-body {
        height: auto;
        margin: 0 0 0 2;
    }
    .entry-foot {
        height: auto;
        margin: 0;
    }
    .entry-system {
        height: auto;
        margin: 0 0 1 2;
    }
    .entry-system.tone-warning {
        color: $warning;
    }
    .entry-system.tone-error {
        color: $error;
    }
    .entry-system.tone-success {
        color: $success;
    }
    #slash-autocomplete {
        height: auto;
        max-height: 8;
        margin: 0 1;
        background: $surface;
        border: round $panel-lighten-2;
        display: none;
    }
    #composer-sep {
        margin: 0 1;
        color: $panel-lighten-2;
    }
    #composer-wrap {
        height: auto;
        max-height: 8;
        padding: 0 1;
        background: transparent;
    }
    #composer-row {
        height: auto;
        max-height: 6;
        background: transparent;
    }
    #composer-gutter {
        width: 2;
        height: 1;
    }
    #composer {
        width: 1fr;
        height: auto;
        min-height: 1;
        max-height: 6;
        border: none;
        background: transparent;
        padding: 0;
    }
    #composer:focus {
        border: none;
    }
    #composer-meta {
        height: 1;
        padding: 0 0 0 2;
    }
    #status-bar {
        height: 1;
        padding: 0 1;
        background: transparent;
        border: none;
    }
    ModalScreen {
        align: center middle;
        background: rgba(0, 0, 0, 0.25);
    }
    .overlay-box {
        width: 68;
        max-width: 94%;
        height: auto;
        max-height: 20;
        background: #161920;
        border: round #485163;
        padding: 0 1;
    }
    .overlay-wide {
        width: 82;
    }
    .overlay-title {
        height: 1;
        text-style: bold;
        padding: 0 1;
        color: #e6edf3;
    }
    .overlay-search {
        height: 1;
        border: none;
        background: #1f242e;
        color: #e6edf3;
        padding: 0 1;
        margin: 0;
    }
    .overlay-search:focus {
        border: none;
        background: #252b37;
    }
    .overlay-options {
        height: auto;
        max-height: 13;
        background: transparent;
        border: none;
        padding: 0;
    }
    .overlay-detail {
        height: auto;
        max-height: 4;
        color: #9aa4b2;
        padding: 0 1;
    }
    .overlay-hint {
        height: 1;
        color: #7d8796;
        padding: 0 1;
    }
    """

    BINDINGS = [
        Binding("ctrl+p", "command_palette", "Palette", show=False),
        Binding("ctrl+x", "leader_key", "Leader", show=False),
        Binding("ctrl+b", "toggle_sidebar", "Sidebar", show=False),
        Binding("ctrl+n", "new_session", "New Session", show=False),
        Binding("ctrl+g", "external_editor", "Editor", show=False),
        Binding("ctrl+o", "toggle_tool_details", "Tool Details", show=False),
        Binding("ctrl+t", "pick_reasoning", "Reasoning", show=False),
        Binding("f2", "pick_provider", "Provider", show=False),
        Binding("f3", "pick_model", "Model", show=False),
        Binding("f4", "pick_reasoning", "Reasoning", show=False),
        Binding("f5", "browse_sessions", "Sessions", show=False),
        Binding("ctrl+c,ctrl+shift+c", "ctrl_c", "Copy or Cancel", show=False),
        Binding("escape", "escape_action", "Cancel/Close", show=False),
        Binding("ctrl+q", "quit_app", "Quit", show=False),
    ]

    def __init__(self, state: Any, project: str, workspace: Path | str | None = None,
                 *, backend: str = "codex", session: str | None = None) -> None:
        super().__init__(ansi_color=True)
        self.state = state
        self.project = project_id(project)
        self.workspace = Path(workspace or Path.cwd()).resolve()
        self.config = settings(state)
        self.backend = backend if backend in BACKENDS else self.config["backend"]
        self.model: str | None = self.config["model"].get(self.backend)
        self.effort: str | None = self.config["effort"].get(self.backend)
        self.session: str | None = session
        self._session_name = None
        self.portable_handoff = False
        self.routing_mode = "manual"
        self.routing_preset = "balanced"
        self.inventory_cache: dict[str, dict[str, Any]] = {}
        self._sidebar_enabled = False
        self._turn_active = False
        self._local_operation = False
        self._codex_prewarming = False
        self._leader_pending = False
        self._show_tool_details = False
        self._refreshing_backend: str | None = None
        self._switch_generation = 0
        self._cancel_event = threading.Event()
        self._active_run_id: str | None = None
        self._persistent_codex = PersistentWslCodex()
        if self.session:
            row = Sessions(self.state, self.project).get(self.session)
            self.workspace = Path(row["workspace"])
            self._session_name = row.get("name")

    def copy_to_clipboard(self, text: str) -> None:
        """Write copied text to real OS clipboard in addition to Textual OSC-52."""
        os_clipboard.write_text(text)
        super().copy_to_clipboard(text)

    def _effective_model(self) -> str:
        if self.model:
            return self.model
        if self.backend == "codex":
            return VERIFIED_DEFAULT_MODEL
        if self.backend == "antigravity":
            return "gemini-4-hydrogen-medium"
        allowed = self.config.get("allowed_opencode_providers") or []
        if "opencode" in allowed or self.config.get("opencode_provider") == "opencode":
            return "opencode/big-pickle"
        return "unselected"

    def _effective_effort(self) -> str | None:
        if self.effort:
            return self.effort
        if self.backend == "codex":
            return "medium"
        return None

    def compose(self) -> ComposeResult:
        with Horizontal(id="workspace-row"):
            yield SessionSidebar(id="session-sidebar")
            with Vertical(id="main-pane"):
                yield VerticalScroll(id="transcript")
                yield SlashAutocomplete(id="slash-autocomplete")
                yield Rule(line_style="heavy", id="composer-sep")
                with Vertical(id="composer-wrap"):
                    with Horizontal(id="composer-row"):
                        yield Static(Text("› ", style="bold cyan"), id="composer-gutter")
                        yield PromptComposer(id="composer", soft_wrap=True)
                    yield Static("", id="composer-meta")
        yield Static("", id="status-bar")

    def on_mount(self) -> None:
        self.theme = "ansi-dark"
        self._sync_chrome()
        if not self.session:
            self._mount_heading()
        if self.session:
            self._load_session_history(self.session)
        self.query_one("#composer", PromptComposer).focus()
        self.call_after_refresh(self._warm_inventory, self.backend, self._switch_generation)

    def on_unmount(self) -> None:
        self._persistent_codex.close()

    def on_screen_resume(self) -> None:
        self.query_one("#composer", PromptComposer).focus()

    def on_resize(self, event: events.Resize) -> None:
        sidebar = self.query_one("#session-sidebar", SessionSidebar)
        sidebar.display = self._sidebar_enabled and event.size.width >= 100
        self._sync_chrome()

    def _warm_inventory(self, backend_name: str, gen: int) -> None:
        self._refreshing_backend = backend_name
        config = self.config
        allowed = tuple(sorted(config.get("allowed_opencode_providers", [])))
        app = self.app

        def worker():
            cap = None
            try:
                def _load():
                    cli = NativeCLI(backend_name)
                    hint = cli.auth() if backend_name == "codex" else None
                    c = cli.capabilities(include_wsl_auth=True, allow_cache=False, config=config, wsl_auth_hint=hint)
                    inv = cli.models(detailed=True, use_cache=True, allowed_opencode_providers=allowed)
                    return c, inv

                cap, inv = provider_cache.single_flight(f"warm:{backend_name}:{allowed}", _load)
                self.inventory_cache[backend_name] = inv
            except Exception:
                pass
            finally:
                if self._refreshing_backend == backend_name:
                    self._refreshing_backend = None
            if cap is not None and gen == self._switch_generation and app.is_running:
                try:
                    app.call_from_thread(self._on_warm_complete, backend_name, cap)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_warm_complete(self, backend_name: str, _cap: dict[str, Any]) -> None:
        if backend_name == self.backend:
            self._sync_chrome()

    def _sync_chrome(self) -> None:
        snap = _backend_status_snapshot(self.backend, self.config)
        gutter = self.query_one("#composer-gutter", Static)
        gutter.update(Text("⋯ ", style="yellow") if self._turn_active else Text("› ", style="bold cyan"))

        meta = Text()
        live = bool(snap.get("live_enabled"))
        meta.append(f"{self.backend}", style="green" if live else "yellow")
        if self.backend == "opencode":
            meta.append(" (chat-only)", style="yellow")
        meta.append(f" · {self._effective_model()}", style="dim")
        eff = self._effective_effort()
        if eff:
            meta.append(f" · {eff}", style="dim")
        if self._local_operation:
            meta.append("   local operation (55s limit)", style="yellow")
        elif self._turn_active:
            meta.append("   streaming… (esc cancel)", style="yellow")
        elif self._refreshing_backend == self.backend:
            meta.append("   refreshing…", style="dim")
        elif not live:
            meta.append("   blocked (f2 switch)", style="yellow")
        elif self._leader_pending:
            meta.append("   ^x (m:model p:provider l:sessions n:new c:compact e:editor t:theme)", style="cyan")
        width = self.size.width or 80
        meta.truncate(max(1, width - 5), overflow="ellipsis")
        self.query_one("#composer-meta", Static).update(meta)
        status = Text(no_wrap=True, overflow="ellipsis")
        status.append(self._project_label(), style="bold")
        if self.session:
            status.append("  /  " + (self._session_name or self.session[:8]), style="cyan")
        else:
            status.append("  /  new session", style="dim")
        if width >= 76:
            status.append("     F5 resume   Ctrl+N new   /help", style="dim")
        self.query_one("#status-bar", Static).update(status)
        for banner in self.query("#welcome-banner"):
            banner.update(self._heading(snap))

    def _project_label(self):
        return self.workspace.name if self.project.startswith("dir-") else self.project

    def _heading(self, snap):
        available = max(16, (self.query_one("#main-pane").size.width or self.size.width) - 5)
        text = Text()
        text.append("AETHEL", style="bold cyan")
        text.append("  /  Harness\n" if self.size.height < 15 else "  /  Harness\n\n", style="dim")
        status = "checking"
        if self.backend == "antigravity":
            status = "discovery only"
        elif self.backend == "opencode":
            status = "chat only" if snap.get("live_enabled") else "unavailable"
        elif not snap.get("live_enabled"):
            status = "run aethel doctor"
        elif snap.get("wsl_auth_status") == "chatgpt_file_login_ready":
            status = "ready" if not snap.get("stale") else "cached"
        elif snap.get("wsl_auth_status") not in (None, "unchecked"):
            status = "check login"
        elif self._refreshing_backend is None:
            status = "login unchecked"
        values = [("Project", self._project_label()), ("Session", self._session_name or (self.session or "New")[:8]),
                  ("Provider", self.backend + " / " + status), ("Model", self._effective_model())]
        for key, value in values:
            text.append(f"{key:<10}", style="dim")
            label = Text(terminal_text(value).replace("\n", " "))
            label.truncate(available - 10, overflow="ellipsis")
            text.append(label.plain, style="bold" if key == "Project" else "green" if key == "Provider" and status == "ready" else "")
            text.append("\n")
        if self.size.height >= 15:
            text.append("\n")
        for key, action in [("F5", "Resume"), ("Ctrl+N", "New"), ("/help", "Commands")]:
            text.append(key, style="bold cyan")
            text.append(" " + action + "   ")
        return text

    def _refresh_sidebar(self) -> None:
        if not self.query_one("#session-sidebar", SessionSidebar).display:
            return
        rows = Sessions(self.state, self.project).list()
        self.query_one("#session-sidebar", SessionSidebar).refresh_sessions(rows, self.session)

    def _append_transcript(self, widget: Any) -> None:
        transcript = self.query_one("#transcript", VerticalScroll)
        transcript.mount(widget)
        transcript.scroll_end(animate=False)

    def _mount_heading(self) -> None:
        self._append_transcript(Static(self._heading(_backend_status_snapshot(self.backend, self.config)),
                                       id="welcome-banner", classes="welcome-banner"))

    def _remove_welcome_banner(self) -> None:
        for banner in self.query("#welcome-banner"):
            banner.remove()

    def _load_session_history(self, session_id: str) -> None:
        mgr = Sessions(self.state, self.project)
        for turn in mgr.turns(session_id, limit=20):
            self._append_transcript(UserEntry(turn.get("objective") or ""))
            entry = AssistantEntry(
                initial_text=terminal_text(turn.get("answer") or ""),
                initial_status=str(turn.get("status", "completed")),
                usage=turn.get("usage"),
                duration=(turn["timings"]["end_to_end_ui_ms"] / 1000
                          if (turn.get("timings") or {}).get("end_to_end_ui_ms") is not None else None),
                error=turn.get("error"),
                show_details=self._show_tool_details,
                backend=turn.get("backend") or turn.get("provider"),
                model=turn.get("model"),
            )
            for item_name, count in (turn.get("items") or {}).items():
                entry.add_activity(f"{item_name} ×{count}" if count > 1 else item_name)
            self._append_transcript(entry)

    async def on_key(self, event: events.Key) -> None:
        if self._leader_pending:
            self._leader_pending = False
            self._sync_chrome()
            mapping = {
                "m": self.action_pick_model,
                "p": self.action_pick_provider,
                "l": self.action_browse_sessions,
                "n": self.action_new_session,
                "c": self.action_compact_session,
                "e": self.action_external_editor,
                "t": self.action_toggle_theme,
                "h": self.action_show_handoff,
            }
            if event.key in mapping:
                event.prevent_default()
                event.stop()
                mapping[event.key]()

    def action_leader_key(self) -> None:
        self._leader_pending = not self._leader_pending
        self._sync_chrome()

    def on_prompt_composer_slash_changed(self, message: PromptComposer.SlashChanged) -> None:
        popup = self.query_one("#slash-autocomplete", SlashAutocomplete)
        composer = self.query_one("#composer", PromptComposer)
        if message.query is None:
            popup.display = False
            composer.set_autocomplete_active(False)
            return
        count = popup.filter_commands(message.query)
        popup.display = count > 0
        composer.set_autocomplete_active(count > 0)

    def on_prompt_composer_autocomplete_nav(self, message: PromptComposer.AutocompleteNav) -> None:
        popup = self.query_one("#slash-autocomplete", SlashAutocomplete)
        composer = self.query_one("#composer", PromptComposer)
        if message.key == "escape":
            popup.display = False
            composer.set_autocomplete_active(False)
            return
        if message.key == "up" and popup.highlighted is not None and popup.highlighted > 0:
            popup.highlighted -= 1
            return
        if message.key == "down" and popup.highlighted is not None and popup.highlighted + 1 < popup.option_count:
            popup.highlighted += 1
            return
        if message.key in ("tab", "enter") and popup.highlighted is not None:
            cmd = str(popup.get_option_at_index(popup.highlighted).id)
            popup.display = False
            composer.set_autocomplete_active(False)
            no_arg = {"/status", "/sessions", "/new", "/compact", "/sidebar", "/skills", "/help", "/exit", "/clear", "/editor", "/models"}
            if message.key == "enter" and cmd in no_arg:
                composer.text = ""
                self._handle_slash(cmd)
            else:
                composer.text = cmd + ("" if cmd in no_arg else " ")
                composer.move_cursor((0, len(composer.text)))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "slash-autocomplete" and event.option.id:
            composer = self.query_one("#composer", PromptComposer)
            event.option_list.display = False
            composer.set_autocomplete_active(False)
            composer.text = str(event.option.id) + " "
            composer.focus()

    def on_session_sidebar_session_action(self, message: SessionSidebar.SessionAction) -> None:
        if message.action == "resume" and message.session_id:
            self._resume_session(message.session_id)

    def on_prompt_composer_submitted(self, message: PromptComposer.Submitted) -> None:
        text = message.text.strip()
        if not text:
            return
        if text.startswith("/"):
            self._handle_slash(text)
            return
        self._submit_prompt(text)

    def _switch_backend(self, name: str) -> None:
        if name not in BACKENDS:
            self._append_transcript(SystemEntry("Choose codex, antigravity, or opencode.", tone="error"))
            return
        previous = self.backend
        self.backend = name
        self.model = self.config["model"].get(name)
        self.effort = self.config["effort"].get(name)
        self._switch_generation += 1
        snap = _backend_status_snapshot(name, self.config)
        if self.session and previous != name:
            self.portable_handoff = True
            preview = Sessions(self.state, self.project).handoff_preview(self.session, target_backend=name)
            self._append_transcript(SystemEntry(
                f"switched {previous} -> {name} on {self.session[:8]} "
                f"({preview['turns_included']} portable turns; native thread stays with {previous})",
                tone="warning" if not snap.get("live_enabled") else "dim",
            ))
        elif not snap.get("live_enabled") and snap.get("blocker"):
            self._append_transcript(SystemEntry(f"{name}: {snap['blocker']}", tone="warning"))
        self._sync_chrome()
        self._warm_inventory(name, self._switch_generation)

    def _resume_session(self, session_id: str) -> None:
        mgr = Sessions(self.state, self.project)
        if self._turn_active:
            self.notify("Finish or cancel this turn before resuming a session")
            return
        row = mgr.get(session_id)
        self.session = row["id"]
        self._session_name = row.get("name")
        self.workspace = Path(row["workspace"])
        turns = mgr.turns(self.session, limit=1)
        last_backend = turns[-1].get("backend") if turns else None
        self.portable_handoff = bool(last_backend and last_backend != self.backend)
        transcript = self.query_one("#transcript", VerticalScroll)
        for child in list(transcript.children):
            child.remove()
        self._load_session_history(self.session)
        self._append_transcript(SystemEntry(f"resumed session {self.session[:8]} ({self.workspace})", tone="success"))
        self._sync_chrome()
        self._refresh_sidebar()

    def _submit_prompt(self, prompt: str, edit_paths=None) -> None:
        if self._codex_prewarming:
            self._append_transcript(SystemEntry("Codex is prewarming. Resubmit when it finishes.", tone="warning"))
            composer = self.query_one("#composer", PromptComposer)
            if not composer.text:
                composer.text = prompt
            return
        if self._turn_active:
            self._append_transcript(SystemEntry("turn active — press esc or ctrl+c (no selection) to cancel", tone="warning"))
            return
        self._remove_welcome_banner()
        submitted_at = time.monotonic()
        chosen_backend = self.backend
        chosen_model = self.model
        chosen_effort = self.effort
        self._append_transcript(UserEntry(prompt))
        entry = AssistantEntry(
            show_details=self._show_tool_details,
            backend=chosen_backend,
            model=chosen_model or self._effective_model(),
        )
        self._append_transcript(entry)
        self._turn_active = True
        self._cancel_event.clear()
        self._active_run_id = None
        self._sync_chrome()
        self._execute_turn_worker(prompt, entry, chosen_backend, chosen_model, chosen_effort, submitted_at,
                                  self.routing_mode, self.routing_preset, edit_paths)

    @work(thread=True)
    def _execute_turn_worker(self, prompt: str, entry: AssistantEntry,
                             chosen_backend: str, chosen_model: str | None,
                             chosen_effort: str | None, submitted_at: float,
                             routing_mode: str = "manual", routing_preset: str = "balanced", edit_paths=None) -> None:
        def on_event(row: dict[str, Any]) -> None:
            kind = row.get("type")
            if kind == "message":
                if row.get("delta"):
                    full_text = row.get("full_text")
                    self.app.call_from_thread(
                        entry.append_delta, terminal_text(row.get("text", "")),
                        terminal_text(full_text) if isinstance(full_text, str) else None,
                    )
                else:
                    self.app.call_from_thread(entry.set_markdown, terminal_text(row.get("text", "")))
            elif kind in ("progress", "tool"):
                name = terminal_text(row.get("name", "event"))
                failed = bool(row.get("failed"))
                detail = terminal_text(row.get("detail", ""))
                self.app.call_from_thread(entry.add_activity, f"{name}{' (failed)' if failed else ''}", failed=failed, detail=detail)

        def on_run_started(run_id: str) -> None:
            self._active_run_id = run_id
            if self._cancel_event.is_set():
                self.state.cancel(self.project, run_id)

        try:
            strict = routing_mode == "smart"
            if strict:
                from .smart_mode import select_execution_route

                decision = select_execution_route(prompt, state=self.state, project=self.project, preset=routing_preset)
                chosen_backend, chosen_model, chosen_effort = decision.backend, decision.model, decision.effort
                self.app.call_from_thread(self._show_routed_selection, entry, decision)
            result = run_turn(
                self.state, self.project, prompt,
                backend=chosen_backend, model=chosen_model, effort=chosen_effort,
                workspace=self.workspace, session=self.session,
                on_event=on_event, quiet=True, on_run_started=on_run_started,
                submitted_at=submitted_at, edit_paths=edit_paths,
                background_discovery=True,
                require_persistent=chosen_backend == "codex",
                persistent_codex=self._persistent_codex if chosen_backend == "codex" else None,
            )
            self.app.call_from_thread(self._on_turn_done, entry, result, None, submitted_at)
        except Exception as exc:
            self.app.call_from_thread(self._on_turn_done, entry, None, str(exc), submitted_at)

    def _show_routed_selection(self, entry, decision):
        entry._backend, entry._model = decision.backend, decision.model
        self._append_transcript(SystemEntry(decision.reason))

    @work(thread=True, group="codex-prewarm", exclusive=True)
    def _prewarm_codex(self, project, workspace, session):
        try:
            self._persistent_codex.scope(project, workspace, session)
            report = self._persistent_codex.prewarm(workspace)
            message = f"Codex prewarm: {report['status']} · {report.get('sessions', 0)} model starts"
        except (OSError, ValueError) as exc:
            message = terminal_text(str(exc))
        self.app.call_from_thread(self._finish_prewarm, message)

    def _finish_prewarm(self, message):
        self._codex_prewarming = False
        self._append_transcript(SystemEntry(message))

    def _on_turn_done(self, entry: AssistantEntry, result: dict[str, Any] | None,
                      error: str | None, submitted_at: float | None = None) -> None:
        self._turn_active = False
        self._active_run_id = None
        if error is not None:
            error = terminal_text(error).strip().partition("\n")[0][:160] or "Turn failed"
            if error.startswith("OpenCode catalog is unavailable") and self.backend == "opencode":
                self._warm_inventory("opencode", self._switch_generation)
            status = "blocked" if any(k in error.lower() for k in ("isolated", "sandbox", "login", "authorized", "free-tier", "metered", "ready")) else "error"
            entry.finish(status=status, error=error)
            if status == "blocked":
                self._append_transcript(SystemEntry("No turn sent. Check aethel doctor.", tone="warning"))
            self._sync_chrome()
            return
        assert result is not None
        self.session = result.get("aethel_session_id") or self.session
        entry._backend = result.get("backend") or entry._backend
        entry._model = result.get("model") or entry._model
        if result.get("review"):
            self._append_transcript(SystemEntry(result["review"]))
        answer = result.get("answer")
        entry.finish(
            status=result.get("status", "completed"),
            usage=result.get("usage"),
            error=result.get("error"),
            final_text=terminal_text(answer) if isinstance(answer, str) else None,
        )
        if submitted_at is not None:
            # Wait for both layout and any transcript scroll scheduled by the final render.
            entry.call_after_refresh(entry.call_after_refresh, self._record_turn_display, entry, result, submitted_at)
        self._sync_chrome()
        self._refresh_sidebar()

    def _record_turn_display(self, entry: AssistantEntry, result: dict[str, Any], submitted_at: float) -> None:
        body = entry.query_one("#entry-body", Static)
        visible = (not entry._mount_flush_pending and entry.screen.can_view_partial(body)
                   if entry._text else entry.screen.can_view_partial(entry))
        elapsed = time.monotonic() - submitted_at
        first = entry._first_visible_at
        if visible and entry._text and first is None:
            first = submitted_at + elapsed
        display_timings = {
            "first_visible_text_offset_ms": round((first - submitted_at) * 1000, 2) if first is not None else None,
            "end_to_end_ui_ms": round(elapsed * 1000, 2) if visible else None,
        }
        entry._build_footer(
            usage=result.get("usage"), duration=elapsed if visible else None, error=result.get("error"),
        )
        entry._render_footer()
        if result.get("id") and result.get("project"):
            self._persist_display_timings(result["project"], result["id"], display_timings)

    @work(thread=True)
    def _persist_display_timings(self, project: str, run_id: str, timings: dict[str, Any]) -> None:
        self.state.record_display_timings(project, run_id, timings)

    @work(thread=True)
    def _local_edit(self, project, workspace, session, line):
        from .edits import local_edit

        try:
            message = local_edit(self.state, project, workspace, session, line)
        except Exception as exc:
            message = terminal_text(str(exc))
        self.app.call_from_thread(self._finish_local_edit, message)

    def _finish_local_edit(self, message):
        self._turn_active = self._local_operation = False
        self._append_transcript(SystemEntry(message))
        self._sync_chrome()

    def _handle_slash(self, line: str) -> None:
        from .cli import dispatch, parser

        try:
            if line.startswith("/edit "):
                from .edits import parse_edit

                paths, task = parse_edit(line)
                self._submit_prompt(task, paths)
                return
            parts = shlex.split(line)
        except ValueError as exc:
            self._append_transcript(SystemEntry(str(exc), tone="error"))
            return
        command, *values = parts
        if command in {"/apply", "/diff", "/rollback", "/test"}:
            if self._turn_active or self._codex_prewarming:
                self.notify("Finish the current operation first")
                return
            self._turn_active = self._local_operation = True
            self._append_transcript(SystemEntry(f"Running {command} ..."))
            self._local_edit(self.project, self.workspace, self.session, line)
            return
        if self._turn_active and command in {"/project", "/prewarm"}:
            self.notify("Finish or cancel this turn first")
            return
        if command == "/exit":
            self.action_quit_app()
        elif command == "/help":
            table = Table(show_header=False, box=None, padding=(0, 2, 0, 0))
            table.add_column("Cmd", style="bold cyan")
            table.add_column("Args", style="yellow")
            table.add_column("Desc", style="dim")
            for cmd, args, desc in SLASH_COMMANDS:
                table.add_row(cmd, args, desc)
            self._append_transcript(SystemEntry(table))
        elif command == "/sidebar":
            self.action_toggle_sidebar()
        elif command == "/clear":
            self.action_clear_transcript()
        elif command == "/new":
            self.action_new_session()
        elif command == "/editor":
            self.action_external_editor()
        elif command == "/theme":
            if values and values[0] in ("ansi-dark", "ansi-light", "dark", "light"):
                self.theme = "ansi-dark" if values[0] in ("ansi-dark", "dark") else "ansi-light"
            else:
                self.action_toggle_theme()
        elif command == "/provider":
            if not values:
                self.action_pick_provider()
            elif len(values) == 1:
                self._switch_backend(values[0])
            else:
                self._append_transcript(SystemEntry("usage: /provider [codex|antigravity|opencode]", tone="error"))
        elif command in ("/model", "/models"):
            if not values:
                self.action_pick_model()
            else:
                self._select_model_by_id(values[0])
        elif command == "/reasoning":
            if not values:
                self.action_pick_reasoning()
            else:
                self._select_effort(values[0])
        elif command == "/prewarm" and not values:
            if self._turn_active or self._codex_prewarming:
                self._append_transcript(SystemEntry("A turn or prewarm is already active.", tone="warning"))
            elif "codex" not in self.config.get("enabled", ()):
                self._append_transcript(SystemEntry("Codex is disabled.", tone="warning"))
            else:
                self._codex_prewarming = True
                self._prewarm_codex(self.project, self.workspace, self.session)
        elif command == "/mode":
            from .smart_mode import AUTONOMOUS_MULTI_MODEL_ENABLED, ROUTING_PRESETS

            if not values:
                self._append_transcript(SystemEntry(
                    f"mode: {self.routing_mode} (preset={self.routing_preset}, autonomous_multi_model={AUTONOMOUS_MULTI_MODEL_ENABLED})"
                ))
            elif values[0] == "manual" and len(values) == 1:
                self.routing_mode = "manual"
                self._append_transcript(SystemEntry(f"mode: manual (autonomous_multi_model={AUTONOMOUS_MULTI_MODEL_ENABLED})", tone="success"))
            elif values[0] == "smart" and len(values) <= 2:
                preset = values[1] if len(values) == 2 else self.routing_preset
                if preset not in ROUTING_PRESETS:
                    self._append_transcript(SystemEntry("usage: /mode smart [balanced|economy|quality]", tone="error"))
                else:
                    self.routing_mode = "smart"
                    self.routing_preset = preset
                    self._append_transcript(SystemEntry(
                        f"mode: smart ({self.routing_preset}, autonomous_multi_model={AUTONOMOUS_MULTI_MODEL_ENABLED})",
                        tone="success",
                    ))
            else:
                self._append_transcript(SystemEntry("usage: /mode [manual|smart [balanced|economy|quality]]", tone="error"))
        elif command == "/route":
            from .smart_mode import preview_route

            allowed_oc = tuple(
                self.config.get("allowed_opencode_providers")
                or (["opencode"] if self.config.get("opencode_provider") == "opencode" else [])
            )
            try:
                res = preview_route(
                    " ".join(values) if values else "hi",
                    state=self.state, project=self.project,
                    mode=self.routing_mode, preset=self.routing_preset,
                    enabled_backends=self.config.get("enabled", ["codex"]),
                    manual_backend=self.backend, manual_model=self.model, manual_effort=self.effort,
                    allowed_opencode_providers=allowed_oc, execution_qualified=True,
                )
                self._append_transcript(SystemEntry(json.dumps(res, indent=2)))
            except ValueError as exc:
                self._append_transcript(SystemEntry(str(exc), tone="error"))
        elif command == "/capabilities" and len(values) <= 1:
            from .smart_mode import capabilities_payload

            allowed_oc = tuple(
                self.config.get("allowed_opencode_providers")
                or (["opencode"] if self.config.get("opencode_provider") == "opencode" else [])
            )
            self._append_transcript(SystemEntry(json.dumps(
                capabilities_payload(
                    state=self.state, project=self.project,
                    backend=values[0] if values else None, allowed_opencode_providers=allowed_oc,
                ),
                indent=2,
            )))
        elif command == "/quota" and not values:
            from .smart_mode import quota_payload

            allowed_oc = tuple(
                self.config.get("allowed_opencode_providers")
                or (["opencode"] if self.config.get("opencode_provider") == "opencode" else [])
            )
            self._append_transcript(SystemEntry(json.dumps(
                quota_payload(state=self.state, project=self.project, allowed_opencode_providers=allowed_oc),
                indent=2,
            )))
        elif command == "/rename":
            try:
                result = Sessions(self.state, self.project).rename(self.session, " ".join(values))
                self._session_name = result["name"]
                self._sync_chrome()
                self._append_transcript(SystemEntry(f"Renamed session to {result['name']}"))
                self._refresh_sidebar()
            except ValueError as exc:
                self._append_transcript(SystemEntry(str(exc), tone="error"))
        elif command == "/sessions":
            self.action_browse_sessions()
        elif command == "/resume" and len(values) == 1:
            try:
                self._resume_session(values[0])
            except ValueError as exc:
                self._append_transcript(SystemEntry(str(exc), tone="error"))
        elif command == "/compact":
            self.action_compact_session()
        elif command == "/handoff":
            self._show_handoff_for(values[0] if values else self.session)
        elif command == "/status":
            self.action_show_status()
        elif command == "/perf" and len(values) <= 1:
            rows = self.state.runs(self.project, values[0] if values else None)
            timings = rows[0].get("timings") if rows else None
            if timings and timings.get("schema") == 2:
                self._append_transcript(SystemEntry(json.dumps(timings, indent=2)))
            else:
                self._append_transcript(SystemEntry("No current-schema timing record for that run.", tone="dim"))
        elif command == "/project" and 1 <= len(values) <= 2:
            try:
                path = Path(values[1]).resolve(strict=True) if len(values) == 2 else self.workspace
                if not path.is_dir():
                    raise ValueError("Project workspace must be a directory")
                self.project = project_id(values[0])
                self.workspace = path
                self._session_name = None
                self.session = None
                self.portable_handoff = False
                self._sync_chrome()
                self._refresh_sidebar()
                self._append_transcript(SystemEntry(f"project {self.project} ({self.workspace})", tone="success"))
            except (OSError, ValueError) as exc:
                self._append_transcript(SystemEntry(str(exc), tone="error"))
        elif command == "/memory":
            query = " ".join(values) if values else None
            self._render_memory(self.state.memory(self.project, query, limit=10), query)
        elif command == "/skills":
            self.action_show_skills()
        elif command in {"/feedback", "/learn"}:
            try:
                argv = ["runs", "feedback", *values] if command == "/feedback" else ["learn", *(values or ["list"])]
                parsed = parser().parse_args(["--state", str(self.state.root), "--project", self.project, *argv])
                self._append_transcript(SystemEntry(json.dumps(dispatch(parsed), ensure_ascii=True, indent=2)))
            except (SystemExit, ValueError, OSError) as exc:
                self._append_transcript(SystemEntry(str(exc), tone="error"))
        else:
            self._append_transcript(SystemEntry(f"unknown command: {command} (/help)", tone="error"))

    def _cached_inventory(self) -> dict[str, Any] | None:
        inv = self.inventory_cache.get(self.backend)
        if inv:
            return inv
        allowed = tuple(self.config.get("allowed_opencode_providers", []))
        inv = provider_cache.get_cached_models(self.backend, allowed)
        if inv:
            self.inventory_cache[self.backend] = inv
        return inv

    def _select_model_by_id(self, model_id: str) -> None:
        inv = self._cached_inventory()
        if inv is None:
            self._append_transcript(SystemEntry(f"loading {self.backend} models in background — retry once ready", tone="dim"))
            self._warm_inventory(self.backend, self._switch_generation)
            return
        match = next((row for row in inv.get("models", []) if row["id"] == model_id), None)
        if match is None:
            self._append_transcript(SystemEntry(f"model '{model_id}' not found in {self.backend} discovery", tone="error"))
            return
        self._apply_model_row(match)

    def _apply_model_row(self, row: dict[str, Any]) -> None:
        self.model = row["id"]
        efforts = row.get("efforts") or []
        if self.effort not in efforts:
            self.effort = row.get("default_effort") if row.get("default_effort") in efforts else None
        tag, _ = _availability_tag(row)
        note = f"model {row['id']} [{tag}]"
        if row.get("availability") == "metered_api_unapproved":
            note += " — metered API unapproved by default"
        self._append_transcript(SystemEntry(note, tone="warning" if row.get("availability") == "metered_api_unapproved" else "dim"))
        self._sync_chrome()

    def _select_effort(self, effort: str) -> None:
        target_id = self._effective_model()
        inv = self._cached_inventory() or {"models": [{"id": target_id, "efforts": []}]}
        row = next((r for r in inv.get("models", []) if r["id"] == target_id), {"id": target_id, "efforts": []})
        efforts = row.get("efforts") or []
        if effort not in efforts:
            self._append_transcript(SystemEntry(f"effort '{effort}' unsupported by {target_id}", tone="error"))
            return
        self.effort = effort
        self._sync_chrome()
        self._append_transcript(SystemEntry(f"reasoning {target_id} -> {effort}"))

    def _render_memory(self, rows: list[dict[str, Any]], query: str | None) -> None:
        if not rows:
            self._append_transcript(SystemEntry(f"no memory entries{f' for {query!r}' if query else ''}"))
            return
        table = Table(show_header=False, box=None, padding=(0, 2, 0, 0))
        table.add_column("ID", style="dim")
        table.add_column("Kind", style="yellow")
        table.add_column("Status", style="green")
        table.add_column("Body")
        for row in rows:
            table.add_row(row["id"][:8], row["kind"], row["status"], row["body"][:85])
        self._append_transcript(SystemEntry(table))

    def _show_handoff_for(self, session_id: str | None) -> None:
        if not session_id:
            self._append_transcript(SystemEntry("no active session", tone="warning"))
            return
        try:
            preview = Sessions(self.state, self.project).handoff_preview(session_id, target_backend=self.backend)
            self._append_transcript(SystemEntry(json.dumps(preview, ensure_ascii=True, indent=2)))
        except ValueError as exc:
            self._append_transcript(SystemEntry(str(exc), tone="error"))

    # Actions
    def action_toggle_sidebar(self) -> None:
        self._sidebar_enabled = not self._sidebar_enabled
        sidebar = self.query_one("#session-sidebar", SessionSidebar)
        sidebar.display = self._sidebar_enabled and (self.size.width or 120) >= 100
        if sidebar.display:
            self._refresh_sidebar()

    def action_toggle_theme(self) -> None:
        self.theme = "ansi-light" if self.theme == "ansi-dark" else "ansi-dark"

    def action_toggle_tool_details(self) -> None:
        self._show_tool_details = not self._show_tool_details
        for entry in self.query(AssistantEntry):
            entry.set_show_details(self._show_tool_details)

    def action_external_editor(self) -> None:
        editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
        if not editor:
            self._append_transcript(SystemEntry("set VISUAL or EDITOR to edit prompts externally", tone="warning"))
            return
        composer = self.query_one("#composer", PromptComposer)
        with tempfile.NamedTemporaryFile("w+", suffix=".md", encoding="utf-8", delete=False) as tmp:
            tmp.write(composer.text)
            tmp_path = Path(tmp.name)
        try:
            with self.suspend():
                subprocess.run([*shlex.split(editor, posix=os.name != "nt"), str(tmp_path)], check=False)
            composer.text = tmp_path.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            self._append_transcript(SystemEntry(f"editor failed: {exc}", tone="error"))
        finally:
            tmp_path.unlink(missing_ok=True)
            composer.focus()

    def action_new_session(self) -> None:
        if self._turn_active:
            self.notify("Finish or cancel this turn before starting a session")
            return
        self.session = None
        self._session_name = None
        self.portable_handoff = False
        self._sync_chrome()
        self._refresh_sidebar()
        self.query_one("#transcript", VerticalScroll).remove_children()
        self.call_after_refresh(self._mount_heading)
        self.query_one("#composer", PromptComposer).focus()

    def action_compact_session(self) -> None:
        if not self.session:
            self._append_transcript(SystemEntry("no active session to compact", tone="warning"))
            return
        res = Sessions(self.state, self.project).compact(self.session)
        self._append_transcript(SystemEntry(f"compacted {res['session'][:8]}: {res['context']}", tone="success"))

    def action_show_handoff(self) -> None:
        self._show_handoff_for(self.session)

    def action_clear_transcript(self) -> None:
        transcript = self.query_one("#transcript", VerticalScroll)
        for child in list(transcript.children):
            child.remove()
        self.call_after_refresh(self._mount_heading)

    def action_pick_provider(self) -> None:
        def done(choice: str | None) -> None:
            if choice:
                self._switch_backend(choice)
            self.query_one("#composer", PromptComposer).focus()

        self.push_screen(ProviderPickerModal(self.backend, self.config), callback=done)

    def action_pick_model(self) -> None:
        allowed = self.config.get("allowed_opencode_providers", [])

        def done(row: dict[str, Any] | None) -> None:
            if row:
                self._apply_model_row(row)
            self.query_one("#composer", PromptComposer).focus()

        self.push_screen(ModelPickerModal(self.backend, self._effective_model(), allowed, self.inventory_cache), callback=done)

    def action_pick_reasoning(self) -> None:
        target_id = self._effective_model()
        inv = self._cached_inventory()
        if inv is None:
            self._append_transcript(SystemEntry(f"loading {self.backend} efforts in background…", tone="dim"))
            self._warm_inventory(self.backend, self._switch_generation)
            return
        row = next((r for r in inv.get("models", []) if r["id"] == target_id), {"id": target_id, "efforts": []})

        def done(eff: str | None) -> None:
            if eff:
                self._select_effort(eff)
            self.query_one("#composer", PromptComposer).focus()

        self.push_screen(ReasoningPickerModal(row, self._effective_effort()), callback=done)

    def action_browse_sessions(self) -> None:
        mgr = Sessions(self.state, self.project)

        def on_close(choice: tuple[str, str] | None) -> None:
            if choice:
                action, sid = choice
                if action == "new":
                    self.action_new_session()
                elif action == "resume" and sid:
                    self._resume_session(sid)
            self.query_one("#composer", PromptComposer).focus()

        self.push_screen(SessionBrowserModal(mgr, self.session, self.backend), callback=on_close)

    def action_show_status(self) -> None:
        adapter = Registry(self.state).active(self.project)
        snap = _backend_status_snapshot(self.backend, self.config)
        auth = snap.get("wsl_auth_status") or "unchecked"
        self._append_transcript(SystemEntry(
            f"project:{self.project} · workspace:{self.workspace} · backend:{self.backend} "
            f"({'live' if snap.get('live_enabled') else 'blocked'}) · wsl-auth:{auth} · "
            f"adapter:{adapter} · session:{self.session or 'new'}"
        ))
        self._warm_inventory(self.backend, self._switch_generation)

    def action_refresh_models(self) -> None:
        provider_cache.invalidate(self.backend)
        self._append_transcript(SystemEntry(f"refreshing {self.backend} models…"))
        self._refresh_worker(self.backend, self._switch_generation)

    def _refresh_worker(self, backend_name: str, gen: int) -> None:
        app = self.app

        def worker():
            try:
                inv = NativeCLI(backend_name).models(
                    detailed=True, refresh=True, use_cache=True,
                    allowed_opencode_providers=self.config.get("allowed_opencode_providers", []),
                )
            except Exception:
                return
            self.inventory_cache[backend_name] = inv
            if gen == self._switch_generation and app.is_running:
                try:
                    app.call_from_thread(
                        self._append_transcript,
                        SystemEntry(f"{backend_name}: {len(inv.get('models', []))} models ({inv.get('source')})", tone="success"),
                    )
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def action_show_memory(self) -> None:
        self._render_memory(self.state.memory(self.project, None, limit=10), None)

    def action_show_skills(self) -> None:
        table = Table(show_header=False, box=None, padding=(0, 2, 0, 0))
        table.add_column("Skill", style="bold cyan")
        table.add_column("Keywords", style="dim")
        for skill, spec in sorted(skills_catalog().items()):
            table.add_row(skill, ", ".join(spec.get("keywords", [])))
        self._append_transcript(SystemEntry(table))

    def action_show_learn(self) -> None:
        items = Learning(self.state, self.project).list(Thresholds())
        self._append_transcript(SystemEntry(json.dumps(items, ensure_ascii=True, indent=2)))

    def action_ctrl_c(self) -> None:
        """Prioritize OS clipboard copy when any text is selected; otherwise cancel active turn."""
        focused = self.focused
        if isinstance(focused, (PromptComposer, TextArea, Input)):
            sel = getattr(focused, "selected_text", "")
            if sel:
                self.copy_to_clipboard(sel)
                self.notify("copied selection", timeout=1.2)
                return
        screen_sel = self.screen.get_selected_text() if self.screen else None
        if screen_sel:
            self.copy_to_clipboard(screen_sel)
            self.notify("copied transcript selection", timeout=1.2)
            return
        if self._turn_active:
            self.action_cancel_turn()
        else:
            self.notify("nothing selected (ctrl+q or /exit to quit)", timeout=1.5)

    def action_escape_action(self) -> None:
        popup = self.query_one("#slash-autocomplete", SlashAutocomplete)
        if popup.display:
            popup.display = False
            self.query_one("#composer", PromptComposer).set_autocomplete_active(False)
            return
        if self._turn_active:
            self.action_cancel_turn()

    def action_cancel_turn(self) -> None:
        if not self._turn_active:
            self.notify("no active turn (ctrl+q or /exit to quit)", timeout=2.0)
            return
        if self._local_operation:
            self.notify("Local file and test operations finish under a 55s deadline")
            return
        self._cancel_event.set()
        if self._active_run_id:
            self.state.cancel(self.project, self._active_run_id)
        self.notify("cancelling active turn…", severity="warning", timeout=2.5)

    def action_quit_app(self) -> None:
        if self._turn_active:
            self.action_cancel_turn()
            return
        self._persistent_codex.close()
        self.exit(0)
