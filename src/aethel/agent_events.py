"""Normalize native observable event streams without storing their raw contents."""

import json
import re
import time
from collections import Counter

from .state import redact

USAGE = ("input_tokens", "cached_input_tokens", "cache_read_tokens", "output_tokens", "total_tokens")
_HOLD_SECRET_PREFIX = re.compile(
    r"(?i)(?:\bBearer\b|\bsk-[\w-]*|\b(?:ghp_|github_pat_|xox[baprs]-|AKIA)[\w-]*|"
    r"\beyJ[\w.-]*|(?:password|api[-_ ]?key|access[-_ ]?token|refresh[-_ ]?token)|"
    r"\b(?:api|access|refresh)\s*$|----+)"
)


def classification(value):
    if not isinstance(value, str):
        return "provider_error"
    value = value.lower()
    if any(marker in value for marker in (
            "usage limit", "freeusagelimit", "free usage", "gousagelimit",
            "rate limit", "rate_limit", "rate-limit", "too many requests",
            "too_many_requests", "resource_exhausted", "resource exhausted", "429")):
        return "usage_limit"
    if any(marker in value for marker in ("unauthorized", "authentication", "login", "401")):
        return "authentication_required"
    if "timed out" in value or "timeout" in value or "deadline" in value:
        return "timeout"
    if "sandbox" in value or "permission denied" in value:
        return "sandbox_error"
    return "provider_error"


def terminal_text(text):
    return "".join(char for char in redact(text) if char in "\n\t" or char.isprintable())


def dictionary(value):
    return value if isinstance(value, dict) else {}


class AgentEvents:
    def __init__(self, backend, on_event=None):
        self.backend, self.on_event = backend, on_event
        self.events, self.items, self.usage = Counter(), Counter(), {}
        self.session, self.answer, self.completion = None, "", None
        self.tool_errors = 0
        self.verified_tools = Counter()
        self._deltas = {}
        self._emitted_len = {}
        self._opencode_pending = ""
        self._opencode_emitted = 0
        self._codex_delta_buf = ""
        self._codex_delta_emitted = 0
        self._started_at = time.monotonic()
        self._first_event_at = None
        self._first_native_text_at = None
        self._last_native_text_at = None

    def emit(self, event):
        if self.on_event:
            self.on_event(event)

    def _note_native_text(self, text):
        if isinstance(text, str) and text:
            observed = time.monotonic()
            if self._first_native_text_at is None:
                self._first_native_text_at = observed
            self._last_native_text_at = observed

    def _safe_prefix_end(self, buf: str) -> int:
        # Flush up to the latest boundary while holding back any trailing tail that could complete a secret pattern.
        tail_start = max(0, len(buf) - 240)
        m = _HOLD_SECRET_PREFIX.search(buf, tail_start)
        limit = m.start() if m else len(buf)
        if limit == 0:
            return 0
        ws = max(buf.rfind(" ", 0, limit), buf.rfind("\n", 0, limit), buf.rfind("\t", 0, limit))
        return (ws + 1) if ws >= 0 else 0

    def _stream_delta_from(self, raw_buf: str, already_emitted: int, *, final: bool = False) -> int:
        target_end = len(raw_buf) if final else max(already_emitted, self._safe_prefix_end(raw_buf))
        if target_end <= already_emitted:
            return already_emitted
        chunk = raw_buf[already_emitted:target_end]
        # Re-redact across prior context tail to ensure split tokens never leak.
        lookback = max(0, already_emitted - 128)
        redacted_slice = redact(raw_buf[lookback:target_end])
        safe_full = terminal_text(redact(raw_buf[:target_end])[:16000])
        self.answer = safe_full
        emit_text = terminal_text(chunk)
        # If redaction touched the trailing region, send full sanitized cumulative text instead of delta chunk.
        if "[redacted]" in redacted_slice:
            self.emit({"type": "message", "text": safe_full, "delta": False})
        elif emit_text:
            self.emit({"type": "message", "text": emit_text, "delta": True, "full_text": safe_full})
        return target_end

    def message(self, value, *, append=False, delta=False):
        if not isinstance(value, str) or not value:
            return
        text = terminal_text(value[:16000])
        if append:
            self.answer = (self.answer + text)[:16000]
        else:
            self.answer = text
        self.emit({"type": "message", "text": text, "delta": bool(delta)})

    def tool(self, name, failed, *, verified=False):
        # Names may be model-controlled. Keep only safe short identifiers.
        if not isinstance(name, str) or len(name) > 60 or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for ch in name):
            name = "tool"
        self.items[name] += 1
        self.tool_errors += int(failed)
        if verified and not failed:
            self.verified_tools[name] += 1
        self.emit({"type": "tool", "name": name, "failed": failed})

    def native_id(self, value):
        if isinstance(value, str) and 1 <= len(value) <= 100 and all(
                ch.isascii() and (ch.isalnum() or ch in "_-") for ch in value):
            self.session = value

    def feed(self, line):
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError, RecursionError):
            self.events["malformed"] += 1
            return
        if not isinstance(event, dict):
            self.events["malformed"] += 1
            return
        if self._first_event_at is None:
            self._first_event_at = time.monotonic()
        if self.backend == "antigravity":
            self.antigravity(event)
        elif self.backend == "opencode":
            self.opencode(event)
        else:
            self.codex(event)

    def antigravity(self, row):
        event = row.get("event")
        if event == "init":
            self.native_id(row.get("conversation_id"))
            self.events["init"] += 1
            self.emit({"type": "progress", "name": "conversation started"})
        elif event == "step_update":
            self.events["step_update"] += 1
            step = dictionary(row.get("step_update"))
            kind, state = step.get("step_type"), step.get("state")
            if kind == "agent_response" and type(step.get("step_index")) is int:
                index, delta = step["step_index"], step.get("text_delta")
                if isinstance(delta, str) and delta:
                    self._note_native_text(delta)
                    self._deltas[index] = (self._deltas.get(index, "") + delta[:16000])[:16000]
                buf = self._deltas.get(index, "")
                emitted = self._emitted_len.get(index, 0)
                if state == "DONE":
                    self._stream_delta_from(buf, emitted, final=True)
                    self._deltas.pop(index, None)
                    self._emitted_len.pop(index, None)
                else:
                    self._emitted_len[index] = self._stream_delta_from(buf, emitted, final=False)
            elif kind == "tool" and state == "DONE":
                self.tool(step.get("tool_name"), bool(dictionary(step.get("tool_info")).get("error")))
        elif event == "result":
            self.events["result"] += 1
            result = dictionary(row.get("result"))
            self.native_id(result.get("conversation_id"))
            usage = dictionary(result.get("usage"))
            self.usage = {key: usage[key] for key in USAGE if type(usage.get(key)) is int and usage[key] >= 0}
            if isinstance(result.get("response"), str):
                self._note_native_text(result["response"])
                final_text = terminal_text(result["response"][:16000])
                if not self.answer:
                    self.message(final_text)
                else:
                    self.answer = final_text
            self.completion = ("completed" if result.get("status") == "SUCCESS" else
                               classification(str(result.get("error", "")) + " " + str(result.get("status", ""))))

    def opencode(self, row):
        if row.get("method") == "session/update":
            params = dictionary(row.get("params"))
            self.native_id(params.get("sessionId"))
            update = dictionary(params.get("update"))
            kind = update.get("sessionUpdate")
            if kind:
                self.events[kind] += 1
            if kind == "agent_message_chunk":
                content = dictionary(update.get("content"))
                text = content.get("text")
                if content.get("type") == "text" and isinstance(text, str) and text:
                    self._note_native_text(text)
                    self._opencode_pending = (self._opencode_pending + text[:16000])[:16000]
                    self._opencode_emitted = self._stream_delta_from(
                        self._opencode_pending, self._opencode_emitted, final=False
                    )
            elif kind in ("tool_call", "tool_call_update"):
                status = update.get("status")
                if status in ("completed", "failed", "error"):
                    name = update.get("title") or update.get("toolName") or update.get("kind") or "tool"
                    self.tool(name, status in ("failed", "error"), verified=status == "completed")
            return
        if isinstance(row.get("result"), dict) and "stopReason" in row["result"]:
            res = row["result"]
            self.flush_pending()
            usage = dictionary(res.get("usage"))
            for src_key, dst_key in (("inputTokens", "input_tokens"), ("outputTokens", "output_tokens"),
                                     ("totalTokens", "total_tokens"), ("cachedReadTokens", "cache_read_tokens")):
                val = usage.get(src_key)
                if type(val) is int and val >= 0:
                    self.usage[dst_key] = val
            if res.get("stopReason") == "end_turn":
                self.completion = "completed"
            elif self.completion is None:
                self.completion = classification(str(res.get("stopReason")))
            return

        event, part = row.get("type"), dictionary(row.get("part"))
        self.native_id(row.get("sessionID"))
        if event in ("text", "tool_use", "step_start", "step_finish", "error"):
            self.events[event] += 1
        if event == "text" and isinstance(part.get("text"), str):
            self._note_native_text(part["text"])
            self._opencode_pending = (self._opencode_pending + part["text"][:16000])[:16000]
            self._opencode_emitted = self._stream_delta_from(self._opencode_pending, self._opencode_emitted, final=False)
        elif event == "tool_use":
            status = dictionary(part.get("state")).get("status")
            self.tool(part.get("tool"), status == "error", verified=status == "completed")
        elif event == "step_finish":
            self.flush_pending()
            tokens = dictionary(part.get("tokens"))
            for source, target in (("input", "input_tokens"), ("output", "output_tokens"), ("total", "total_tokens")):
                if type(tokens.get(source)) is int and tokens[source] >= 0:
                    self.usage[target] = self.usage.get(target, 0) + tokens[source]
            if self.completion is None and part.get("reason") in ("stop", "end_turn"):
                self.completion = "completed"
        elif event == "error":
            error = dictionary(row.get("error"))
            self.completion = classification(dictionary(error.get("data")).get("message") or error.get("name"))

    def codex(self, row):
        event = row.get("type") or row.get("method")
        params = dictionary(row.get("params"))
        if event in ("thread.started", "turn.started", "turn.completed", "turn.failed", "error", "item.completed",
                     "thread/started", "turn/started", "turn/completed", "item/agentMessage/delta", "item/completed",
                     "thread/tokenUsage/updated"):
            self.events[event] += 1
        if event == "thread.started":
            self.native_id(row.get("thread_id"))
            self.emit({"type": "progress", "name": "thread started"})
        elif event == "thread/started":
            self.native_id(dictionary(params.get("thread")).get("id"))
            self.emit({"type": "progress", "name": "thread started"})
        elif event == "item/agentMessage/delta":
            delta = params.get("delta")
            if isinstance(delta, str) and delta:
                self._note_native_text(delta)
                self._codex_delta_buf = (self._codex_delta_buf + delta[:16000])[:16000]
                self._codex_delta_emitted = self._stream_delta_from(
                    self._codex_delta_buf, self._codex_delta_emitted, final=False
                )
        elif event == "item.completed":
            item = dictionary(row.get("item"))
            kind = item.get("type")
            if kind == "agent_message":
                self._note_native_text(item.get("text"))
                self.message(item.get("text"))
            elif kind in ("command_execution", "mcp_tool_call", "web_search", "file_change"):
                failed = (item.get("status") == "failed" or bool(item.get("error"))
                          or (type(item.get("exit_code")) is int and item["exit_code"] != 0))
                self.tool(kind, failed, verified=item.get("exit_code") == 0 and kind == "command_execution")
        elif event == "item/completed":
            item = dictionary(params.get("item"))
            kind = item.get("type")
            if kind == "agentMessage":
                if self._codex_delta_buf:
                    self._stream_delta_from(self._codex_delta_buf, self._codex_delta_emitted, final=True)
                    self._codex_delta_buf = ""
                    self._codex_delta_emitted = 0
                elif isinstance(item.get("text"), str):
                    self._note_native_text(item["text"])
                    self.message(item["text"])
            elif kind in ("commandExecution", "mcpToolCall", "webSearch", "fileChange"):
                code = item.get("exitCode")
                failed = (item.get("status") in {"failed", "declined"} or bool(item.get("error"))
                          or (type(code) is int and code != 0))
                self.tool(kind.lower(), failed, verified=kind == "commandExecution" and code == 0)
        elif event == "thread/tokenUsage/updated":
            last = dictionary(dictionary(params.get("tokenUsage")).get("last"))
            mapping = {
                "inputTokens": "input_tokens",
                "cachedInputTokens": "cached_input_tokens",
                "outputTokens": "output_tokens",
                "totalTokens": "total_tokens",
            }
            for src_key, dst_key in mapping.items():
                val = last.get(src_key)
                if type(val) is int and val >= 0:
                    self.usage[dst_key] = val
        elif event == "turn.completed":
            usage = dictionary(row.get("usage"))
            self.usage = {key: usage[key] for key in USAGE if type(usage.get(key)) is int and usage[key] >= 0}
            self.completion = "completed"
        elif event == "turn/completed":
            turn = dictionary(params.get("turn"))
            if self._codex_delta_buf:
                self._stream_delta_from(self._codex_delta_buf, self._codex_delta_emitted, final=True)
                self._codex_delta_buf = ""
                self._codex_delta_emitted = 0
            status = turn.get("status", "completed")
            self.completion = "completed" if status == "completed" else classification(str(turn.get("error", status)))
        elif event in ("turn.failed", "error"):
            self.completion = classification(row.get("message") or dictionary(row.get("error")).get("message") or dictionary(params.get("error")).get("message"))

    def flush_pending(self):
        if self._opencode_pending:
            self._stream_delta_from(self._opencode_pending, self._opencode_emitted, final=True)
            self._opencode_pending = ""
            self._opencode_emitted = 0
        if self._codex_delta_buf:
            self._stream_delta_from(self._codex_delta_buf, self._codex_delta_emitted, final=True)
            self._codex_delta_buf = ""
            self._codex_delta_emitted = 0

    def event_timings(self):
        return {
            "first_native_event_offset_ms": round((self._first_event_at - self._started_at) * 1000, 2)
            if self._first_event_at is not None else None,
            "first_native_text_offset_ms": round((self._first_native_text_at - self._started_at) * 1000, 2)
            if self._first_native_text_at is not None else None,
            "native_text_span_ms": round((self._last_native_text_at - self._first_native_text_at) * 1000, 2)
            if self._first_native_text_at is not None else None,
        }

    def result(self, exit_code):
        self.flush_pending()
        status = self.completion or "provider_error"
        if status == "completed" and (exit_code != 0 or not self.answer):
            status = "provider_error"
        return {"status": status, "exit_code": exit_code, "session_id": self.session, "answer": self.answer or None,
                "events": dict(self.events), "items": dict(self.items), "tool_errors": self.tool_errors,
                "verified_tools": dict(self.verified_tools), "provider_status": self.completion or "unverified",
                "transport_status": "completed" if exit_code == 0 else "failed",
                "usage": self.usage or None, "timings": self.event_timings()}

