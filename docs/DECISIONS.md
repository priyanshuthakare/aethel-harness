# Decisions

- Use standard-library Python and Codex CLI JSONL for the personal executor.
- Start with read-only Codex sessions and keep provider options outside adapter content.
- Store memory, run summaries and adapter deployment history in SQLite. Keep raw model event payloads out of the database.
- Restrict first-party adapter candidates to skill-routing keywords. Preserve upstream Hermit artifacts separately as evidence.
- Use a pinned, networkless Linux container for the official trusted offline examples. Preserve a separate WSL Ubuntu installation for testing bubblewrap without changing the existing distro.
- Treat DeepSeek as a separately installed optional SDK backend. Defer account connections and the dashboard.

# Windows beta decisions for December 15, 2026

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

## Clean installation and support boundary

A new sparse clone of 2f2782f excluded the website and installed with fresh Windows HOME and launcher paths. A disposable WSL2 distribution used a new ordinary UID 1917 and empty home. The Python 3.12 slim base was 5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016, test image configuration f98b2626ad219b19f2e8d1fbc97e507612d232a792f7bc7a18204089b785801d, manifest 01bbda207df66e1834eae9b07117b1c0e6e387f15ff00394f7c0b8013116906a and index 00711c5d57c6e317f2bf9c70efe123af02a48c8efeaddf63c1379db7ebf5325c. The image supplied /usr/bin/python3. Installation used the npm package, locked UI dependencies and the existing Docker image. Isolation 735e5629a0b2663206b6cdfd36a3e32c372def751bfbaecea7d7629b9f391710 passed. Doctor correctly required login. Leave that user signed out. Session creation, rename, list and resume passed in separate processes outside the checkout. Windows ran 164 tests with 26 skips.

Separately exercised the missing-image branch with only the tag changed in a temporary copy. Docker reused some build layers. Hermit commit 8281daebf1f6af8b9531d13495926bf3fb9d7e3a and Harness2 commit 1cfe254e8d25b15f37048c3730134686abe60335 produced image 8c3b42642a743cfff4993c402911431e52ee6dbd5e95c729edb1d688450aad8d and archive ef36d1bf7ac51b40c89e36cd96f3d70656d399a1b8c84ab9afd95d90567d12d4. Independent isolation 8f14a30f67d4c375aee549d4b7c555b8d9cf31aa5b609c6db5f2c77569442671 passed with zero model sessions. Generated archives can differ, so setup refuses to replace a differing existing archive.

Keep the launcher checkout-based. Remove the obsolete package entry point and scope uv to the checkout. Report long setup stages, require login for positive provider status and direct unsupported providers to Codex.

## Private release candidate

Use Python version 1.0.0b1 for package, CLI and Codex client metadata. Include the shared version module in the isolation hash. The renewed model-free proof for the daily installation is f2b7524f26fdd270cd9d54086a835b5bf6444db8cdaf1911a6094ad4b3444784. Doctor passed all eight checks. No replacement live plan was necessary or authorized for replay of the successful run. Previous live results are evidence for the earlier build only.

Keep OpenCode catalog rows non-executable even if an older cache advertised readiness. Old subscription setup advice was inconsistent with the beta gate. Retain metadata for discovery. Remove personal paths from examples and historical reports. Keep the site out of the beta deliverable. Use a local pattern scan on all reachable Git objects without emitting values. This is a heuristic with synthetic coverage. No external scanning service received the private history. Record installed dependencies in THIRD_PARTY.md and keep the owner license decision open. No binary redistribution, publication, tagging or deployment.

## Final verification

Installed 94c667a8002d11341b8802ef913b4f85608e7d6f in the updated disposable clone. The renewed new-user proof was 87b7f6f0f59cd3ff511c01c5d2d94a14e238ed89205c667183315922799e62e4. Version, retained session name, blocked login status, sandboxed tests, partial rollback recovery and launcher removal passed. Uninstall preserved the local session. Removed the disposable clone, distribution, test container and image tags. No change to persistent user PATH.

See [the final suite counts](V1.md#final-candidate-checks). All 165 tracked files outside the website decoded as UTF-8 text without NUL bytes. The four opening SVGs parsed and the user-guide links resolved. The offline history scan of candidate 94c667a covered 25 commits, 142 trees and 335 blobs with zero matches. Repeat `python scripts/scan_history.py` at the final documentation commit. Patterns cannot rule out unrecognized or encoded secrets.

**Decision** Allow private Codex beta testing. Hold general distribution pending the owner's project license choice, third-party notice review, a new user's interactive sign-in and a real terminal check. Only the two approved pre-portability turns ran. No pending plan, patch or rollback authorization.
