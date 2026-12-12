# Decisions

- Use standard-library Python and Codex CLI JSONL for the personal executor.
- Start with read-only Codex sessions and keep provider options outside adapter content.
- Store memory, run summaries and adapter deployment history in SQLite. Keep raw model event payloads out of the database.
- Restrict first-party adapter candidates to skill-routing keywords. Preserve upstream Hermit artifacts separately as evidence.
- Use a pinned, networkless Linux container for the official trusted offline examples. Preserve a separate WSL Ubuntu installation for testing bubblewrap without changing the existing distro.
- Treat DeepSeek as a separately installed optional SDK backend. Defer account connections and the dashboard.
