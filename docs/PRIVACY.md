# Privacy and data flow

**Choose a project you can share with Codex.** A read-only sandbox limits writes. It does not make project data confidential from the model. Keep secrets and unrelated sensitive material outside the workspace. Use a dedicated checkout and WSL account for each person.

## When data leaves the computer

- Installation fetches the Python packages, Codex package and, when building, upstream source, base image and build dependencies. Login uses the native Codex flow in the selected WSL account. Background status and catalog discovery may invoke native provider commands. These are separate from model turns.
- A normal Codex request includes your task, runtime instructions and relevant context. Context can include selected skills, memory, the session objective, local paths, identifiers, recent requests and replies, feedback, evaluation summaries and artifact references. Native continuation can retain earlier turns. Inspect `/handoff` before resuming. Exact lightweight greetings omit Aethel's portable context.
- Codex can inspect a read-only project snapshot and send file contents, command output and proposed changes to the provider. The edit target list limits which files may be changed. It does not limit reading to those files. Ordinary Codex model traffic uses the existing `chatgpt.com` and `auth.openai.com` allowlist. Provider processing and retention depend on your account.
- The snapshot uses selected text extensions, up to 1,200 files and 16 MiB total. It skips hidden entries, configured build directories, links, files over 256 KiB and filenames containing `secret`, `credential`, `auth.json` or `token`. These filters cannot recognize every sensitive file. See [the snapshot code](../integrations/hermit/runner_common.py).
- `/diff`, digest approval, rollback and isolated `/test` require no new model turn. The test sandbox is offline. There is no automatic training on these sessions.

## Local records

The checkout's ignored `.aethel` directory contains SQLite history, prompts and replies, paths, configuration, cached status, proof records and the full original and proposed text of reviewed edits. Treat this as sensitive plaintext. Redaction is best effort. WSL can also retain runtime caches and receipts under the user's home. Codex manages its own file login in that home. Do not copy authentication files, share state directories or include their contents in bug reports.

Context-budget demos and the future T3 tool-result index store tool-output SQLite under `.aethel/context-index/` (also covered by the ignored `.aethel` tree). Those DBs can hold truncated previews and searchable snippets of command or tool output from the workspace. Keep that directory with the rest of private checkout state; do not publish or attach it to bug reports.

`/compact` narrows future portable context. It leaves the stored history intact. Uninstall removes the managed launcher only. To retire a checkout, first review any pending changes and preserve records you need. Manage sign-out with the native account tools and remove private state separately under your own retention policy.
