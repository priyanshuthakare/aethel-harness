# Architecture

The checkout CLI validates task inputs and delegates to the runtime. The runtime obtains the SQLite execution slot and assembles a size-bounded prompt using the active routing adapter, selected skills and scoped verified memory. The Codex provider consumes upstream JSONL events and persists a summary through SQLite. Provider configuration and sandbox arguments are outside adapter control.

The registry stores content-addressed declarative routing data. Evaluation compares deterministic fixtures against the active version. Promotion and rollback update the deployment pointer and audit history in one SQLite transaction. Candidate input never executes as code.

Hermit and Harness² offline execution runs separately from Codex task execution in a pinned networkless Linux image. Exports are written to fresh run directories. Their artifacts require independent validation before entering a deployed adapter format.
