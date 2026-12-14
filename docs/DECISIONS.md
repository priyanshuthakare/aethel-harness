# Decisions

- Use standard-library Python and Codex CLI JSONL for the personal executor.
- Start with read-only Codex sessions and keep provider options outside adapter content.
- Store memory, run summaries and adapter deployment history in SQLite. Keep raw model event payloads out of the database.
- Restrict first-party adapter candidates to skill-routing keywords. Preserve upstream Hermit artifacts separately as evidence.
- Use a pinned, networkless Linux container for the official trusted offline examples. Preserve a separate WSL Ubuntu installation for testing bubblewrap without changing the existing distro.
- Treat DeepSeek as a separately installed optional SDK backend. Defer account connections and the dashboard.

# Windows beta decisions ? December 15, 2026

## Live Codex acceptance

The user approved plan `29788421b1857d6241538d5f41dd15492d2b37c56bba081c8618eecaf2e83274` for this run and authorized disposable-only writes. The private runner verified canonical JSON, every source hash, the seed and isolation fingerprint `6490e141358e3885d903f52ffbb3b424862a9e3461e3850e7b98ed3cce5b4b03` before each turn. It reserved a unique local receipt directory and used exactly the plan's three files. No memory, training, editor lease, retry or fallback.

- Run `d42f97b27b754cc3b719a3aeddf65038` took 49.05 seconds. Three successful workspace commands, exact answer 2.
- Run `eb27926c347b414c8c19d86e64525352` took 10.47 seconds. Three successful commands, native continuation, remembered 3 without restating it. Both original files stayed unchanged through review.
- Approved the reviewed two-file diff `f087bdde54d35f1c23f8be7cedc9e2ed5e89f37f9b8846c94bbb9d79fd4b189f` under the disposable-project instruction. Compared every resulting byte against the plan. Isolated unittest discovery ran one test and exited 0.
- Reviewed and used inverse `907972ee4943d93d037fcaae0898c64f7876cb6dd3a93a8d2a345eefff7bade8`. All original bytes matched. Both product approval commands required the full digest. This plan is spent. The receipt lives under the ignored local live-performance directory. No reusable approval was added.

## Opening screen

Captured the old and new Textual screens at 48 and 84 columns using the same neutral workspace and simulated cached login, without a model call. Removed remote font references from the exported SVGs. Replace wrapping ASCII art with fixed labels and keep the composer mounted. Show cached or unchecked readiness explicitly. Run discovery after first paint. Resize tests exercise 44, 84 and 120 columns with blocked background discovery. A separate test exercises rename, resume, new and concise errors.

## Portability and provider scope

Resolve the WSL distribution and login from ignored checkout-local settings, otherwise use WSL defaults. No accounts or credentials ship. The host uses the same target for inventory, login, execution, file operations and launcher management. Codex now binds the target configuration to the input fingerprint and checks the Linux identity and kernel inside both runners. The first model-free proofs after this change were Codex 27b9d162ac6ee944916596dfef7d6c6913409bdbf8670978c9a520a41ef388dc and OpenCode cd00fedc554e867230a18ff58936ef7f80a91ac596b823b7543700a107c995cf. Re-run checks after covered changes.

Only Codex qualifies for this beta. OpenCode has a greeting receipt and no accepted project task. Antigravity still fails independent credential isolation. Keep both discovery-only. Only provider fixtures explicitly substitute the supported set in tests. No product approval or proof switches were added.

## Installation

Use a private checkout per Windows account. Keep the distribution and user selection local. Require Windows Python 3.12+, uv, Git, Linux Docker and a compatible WSL2 distribution. Install the locked UI environment and stage only the three pinned Codex files from the official package. The alternative local archive must pass identical checks. No redistribution of executables or runtime archives. Build from the repository Hermit pins if no matching image exists. Export on an offline read-only Docker run. Require a fresh isolation proof before writing the managed launcher. Login remains interactive. Uninstall preserves the checkout, user state, images and logins. Doctor uses native login status, file hashes, identity and proof checks.

| Input | SHA-256 |
| --- | --- |
| Codex 0.177.1 Linux x64 npm archive | 26b4b7fdce1219ec28debee321fa1472d18272c08a2ca1c8d041f81dd9c23eb1 |
| codex | 601d7a778446c76f8d1df3521d5a72b4a302fd758785f07d533e6ae185230b40 |
| codex-code-mode-host | c44160dedf11941afb996a4d320058faf6eb5635d62ac74421f2ca1fb6286871 |
| bwrap | 512b7d47b27de10e13e86525a03d43c1a85422021b013bb15dc6384ae51f6425 |
| Local Linux Docker image | 38bc537f749a6c3f8bce4edace1707fea7fd530b0c5656cdb5aff5d9013d99d1 |
| Existing local Hermit archive | d3efb924eb114985b9bf6fc601e1e7b09a6c9cd278e3b823b69f00ba9802978c |
