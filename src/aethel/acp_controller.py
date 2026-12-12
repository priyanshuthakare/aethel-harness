"""Bounded persistent ACP session controller for disposable native workers.

This is an offline-qualified building block, not an ordinary routing entry. A
trusted launcher owns transport creation, the approved scope and the durable
admission gate. Completed turns keep one private worker alive for exact-scope
reuse; cancellation, deadlines, crashes and scope changes close it. Transport
errors are never retried inside one turn.
"""

from __future__ import annotations

import threading
import time
import uuid

from .acp_turn import guarded_prompt


class AcpSessionController:
    """Serialize ACP turns over one private worker and invalidate it eagerly."""

    def __init__(self, transport_factory, initialize, *, scope, current_scope, gate,
                 idle_ttl=300.0, clock=time.monotonic):
        if idle_ttl <= 0:
            raise ValueError("ACP idle TTL must be positive")
        self._factory = transport_factory
        self._initialize = initialize
        self._scope = scope
        self._current_scope = current_scope
        self._gate = gate
        self._idle_ttl = float(idle_ttl)
        self._clock = clock
        self._lock = threading.Lock()
        self._transport = None
        self._session_id = None
        self._last_used = 0.0
        self._reaper = None
        self._generation = 0

    @property
    def session_id(self):
        return self._session_id

    @property
    def alive(self):
        transport = self._transport
        if transport is None:
            return False
        process = getattr(transport, "process", None)
        return process is None or process.poll() is None

    def _schedule_reaper(self):
        if self._reaper is not None:
            self._reaper.cancel()
            self._reaper = None
        if self._transport is None:
            return
        generation = self._generation
        timer = threading.Timer(self._idle_ttl + 1.0, self._reap_if_idle, args=(generation,))
        timer.daemon = True
        self._reaper = timer
        timer.start()

    def _reap_if_idle(self, generation):
        if generation != self._generation:
            return
        if not self._lock.acquire(blocking=False):
            return
        try:
            if (generation == self._generation and self._transport is not None
                    and (self._clock() - self._last_used) >= self._idle_ttl):
                self._close_locked()
        finally:
            self._lock.release()

    def _close_locked(self):
        self._generation += 1
        if self._reaper is not None:
            self._reaper.cancel()
            self._reaper = None
        transport = self._transport
        self._transport = None
        self._session_id = None
        self._last_used = 0.0
        if transport is not None:
            try:
                transport.close()
            except Exception:
                pass

    def close(self):
        with self._lock:
            self._close_locked()

    def rebind(self, scope):
        """Discard the current worker before an explicitly approved scope change."""
        with self._lock:
            if scope != self._scope:
                self._close_locked()
                self._scope = scope

    def reap_idle(self):
        """Close an expired idle worker without waiting for the timer."""
        with self._lock:
            if (self._transport is not None
                    and (self._clock() - self._last_used) >= self._idle_ttl):
                self._close_locked()

    def _session_valid(self):
        if self._transport is None or not self._session_id:
            return False
        if (self._clock() - self._last_used) >= self._idle_ttl:
            return False
        if self._current_scope() != self._scope:
            return False
        return self.alive

    def _ensure_session(self):
        if self._session_valid():
            return
        self._close_locked()
        transport = self._factory()
        try:
            session_id = self._initialize(transport, self._scope)
            if not isinstance(session_id, str) or not session_id:
                raise ValueError("ACP worker did not return an owned session")
            if self._current_scope() != self._scope:
                raise ValueError("ACP workspace or authorization changed during initialization")
        except BaseException:
            try:
                transport.close()
            except Exception:
                pass
            raise
        self._transport = transport
        self._session_id = session_id

    def ensure_session(self):
        """Create or reuse the private worker without dispatching a prompt."""
        with self._lock:
            try:
                self._ensure_session()
            except BaseException:
                self._close_locked()
                raise
            self._last_used = self._clock()
            self._schedule_reaper()
            return self._session_id

    def execute_turn(self, prompt, *, deadline, cancelled, request_id=None,
                     on_notification=None, on_dispatch=None):
        """Dispatch exactly one prompt; a failed or interrupted worker is discarded."""
        if not self._lock.acquire(timeout=0.05):
            raise RuntimeError("ACP session is busy")
        try:
            if cancelled() or time.monotonic() >= deadline:
                raise TimeoutError("ACP turn expired before admission")
            try:
                self._ensure_session()
            except BaseException:
                self._close_locked()
                raise
            if cancelled() or time.monotonic() >= deadline:
                self._close_locked()
                raise TimeoutError("ACP turn expired before admission")
            if request_id is None:
                request_id = f"aethel-{uuid.uuid4().hex}"
            try:
                result = guarded_prompt(
                    self._transport, self._session_id, request_id, prompt,
                    scope=self._scope, current_scope=self._current_scope,
                    gate=self._gate, deadline=deadline, cancelled=cancelled,
                    on_notification=on_notification, on_dispatch=on_dispatch,
                )
            except BaseException:
                self._close_locked()
                raise
            self._last_used = self._clock()
            if self._current_scope() != self._scope or not self.alive:
                self._close_locked()
            else:
                self._schedule_reaper()
            return result
        finally:
            self._lock.release()
