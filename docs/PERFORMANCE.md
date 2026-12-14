# Ordinary execution performance

## Windows beta opening

Five separate Windows Python processes used the checkout environment and a temporary project at 120 by 40. Time through focused composer in Textual run_test was 2712, 760, 763, 783 and 771 ms, median 771 ms. The first sample used fresh state. The other samples reused it. This includes imports and mounting, and excludes real display rendering, background discovery completion and any model or worker startup. The difference from the earlier median is small. There is no measured speedup claim.

## Daily terminal startup, December 15, 2026

Five Windows launches from a temporary directory used the existing Python 3.13.7 installation. No prompt was sent.

| Measured boundary | Samples in ms | Median |
| --- | --- | --- |
| Managed launcher through plain terminal exit with piped `/exit` | 296, 273, 261, 261, 279 | 273 ms |
| Fresh Python process through focused composer in Textual 8.2.8 `run_test(size=(120,40))` | 801, 768, 730, 747, 728 | 747 ms |

The second measurement includes imports, SQLite and UI mounting. It excludes physical terminal rendering, completion of background discovery, WSL worker startup and model latency. The first sample used fresh temporary state and subsequent samples reused it. The isolation probes took 14.88 seconds for Codex and 12.95 seconds for OpenCode on their respective runner clocks. They used zero model sessions. Earlier measurements below describe previous revisions. Interactive Codex now requires persistent execution.

## Model-free Codex prewarm

The builder now has a 120-second startup budget. The worker verifies the proof, checks the existing login, initializes the protected App Server and opens an ephemeral read-only thread. It then waits for the host to acknowledge readiness. The 90-second builder turn budget starts with that acknowledgment. Session admission occurs after the acknowledgment.

These model-free Sol Medium measurements used separate workers and the same source workspace. All samples reported zero sessions. Both new samples negotiated `thread/start`. The first populated the ext4 executable cache and the second reused all three executables. Each staged release was checked against the SHA-256 digests bound by the isolation proof.

| Stage | Inherited prewarm | Cache population | Fresh worker, cached binaries |
| --- | ---: | ---: | ---: |
| Runtime preparation | 1.87 s | 2.36 s | 0.059 s |
| Runtime cache verification, included above | — | 2.16 s | 0.038 s |
| Executable staging | 17.76 s | 13.72 s | 1.09 s |
| Source staging from `/mnt/<drive>`, included above | — | 13.12 s | 0 s |
| Sandbox and proxy setup, measured separately | — | 0.79 s | 0.51 s |
| `initialize` | 0.30 s | 3.04 s | 0.57 s |
| `thread/start` | — | 1.38 s | 0.70 s |
| Host prewarm call through report | 48.73 s | 48.48 s | 8.80 s |

The final proof's two cached measurements took 5.53 and 9.38 seconds through the host report, with 1.01 and 1.08 seconds in executable staging. Run `python scripts/time_codex_cold_start.py` for two fresh-worker samples. The existing cache state determines whether the first sample copies from `/mnt/<drive>`. Cold WSL boot and live model latency were outside this measurement.

The strict planner previously spent 39.03 s outside its 5.80 s native turn. Measured contributions included runtime preparation (3.27 s), sandbox preparation (11.19 s, including 10.22 s executable staging, 0.22 s workspace copy and 0.14 s credential staging), App Server initialization (3.58 s), admission preparation (1.54 s, including 1.30 s of thread setup), worker proof hashing (0.37 s) and login check (0.66 s). Those nested counters cannot be added twice. The historical trace did not separately isolate every WSL launch, interpreter/import or controller transport interval.

The earlier `/prewarm` implementation stopped after App Server initialization. Its first sample took **26.78 s** from host wrapper start, including **1.91 s** of runtime extraction before request processing and **8.20 s** of worker request handling. Within the latter, sandbox setup took 6.22 s, including 4.23 s of executable staging and 1.06 s of workspace copy. Initialization took 0.34 s. The remainder includes WSL launch, startup/import and transport outside measured handling. The second request reused the same worker in **1.04 s** host time, with zero extraction, staging, copying or App Server initialization. It still checked the proof, native login and current workspace signature.

## Accepted Codex runtime validation

| Timing | Cold | Warm |
| --- | ---: | ---: |
| Submit to first visible text | 15.89 s | 7.53 s |
| Submit to final visible response | 23.78 s | 7.56 s |
| Native dispatch to completion | 10.92 s | 2.56 s |
| Submission-to-report outside native turn | 12.84 s | 4.97 s |
| Binary SHA-256 verification, nested in proof | 2.58 s | 2.48 s |
| Binary staging | 4.20 s | 0 s |
| Workspace copy | 270 ms | 0 ms |

The two tasks differ, so the wall-time difference includes native execution differences. Warm reuse removed initialization and staging. Proof verification remains the main measured warm local cost. No extra model starts were used. See [the gate](PHASE4_GATE.md).

The practical Codex cold turn took **33.55 s** to visible completion, **20.02 s** to first visible text and **20.84 s** for native dispatch to completion. Readiness took 281 ms, executable SHA verification 1.31 s, executable staging 2.84 s and workspace copying 166 ms. Task acceptance failed closed because no successful command item was observed. The conditional warm turn was skipped. [Gate evidence](PHASE4_GATE.md)

The targeted gate adds `executable_verify_ms` (Codex binary SHA-256), `executable_and_policy_verify_ms` (containing proof interval), `executable_staging_ms` (copy), and `auth_check_ms` to persistent worker reports. Do not sum the first two. The earlier 3.26 s warm non-native interval cannot be decomposed retroactively. No comparable live run was authorized.

## Approved Codex persistent execution

Plan `c45fd615d8413ecfa4489ec63af108cea9bf2e92ab78242fecdd0f0e5d77e235` matched the content and current WSL proof. Two acting leases completed and closed, with zero editors. No one-shot fallback was available to the test.

| Measurement | Cold | Warm |
| --- | ---: | ---: |
| End-to-end UI | 25.682 s | 12.466 s |
| First visible text | 17.136 s | 7.570 s |
| Native dispatch through completion | 13.585 s | 9.167 s |
| Host submission/report outside native turn | 12.088 s | 3.262 s |
| Readiness | 269 ms | 261 ms |
| Runtime preparation | 2,743 ms | 0 ms |
| Workspace copy | 111 ms | 0 ms |
| Sandbox preparation | 3,850 ms | 0 ms |
| App Server initialization | 174 ms | 0 ms |
| Admission setup/acquisition | 768 ms | 33 ms |

Executable verification does not have a dedicated Codex counter. The warm turn reused the WSL worker and native App Server. The cold receipt recorded one thread start, the warm receipt recorded none, and each recorded one turn start and one completion on the same native thread. The warm receipt used native continuation and reported `warm_session: true`. This verifies transport and native thread persistence. Both answers reported that the workspace tool failed to start. The harness returned completed for both turns, so the fixture advanced after the first provider completion. The requested filename, database engine and semantic continuity were not established. See the retained turn JSON and TUI captures. The approval is spent.

[The Phase 4 completion gate](PHASE4_GATE.md) adds separate background catalog timing and cold/warm readiness measurements. The earlier live turn below remains the last authenticated OpenCode validation.

## OpenCode greeting receipt

Windows run `925311987c4840b1897fefb1d80b4cac` and WSL receipt `fa86c00941e3486485cb6e2d2ba0ee9e` match the prompt `hi`, model `opencode/deepseek-v4.1-flash-free`, and usage of 2,568 input and 12 output tokens. They agree on the 35-character final answer. The native stream recorded one text event and no tools. The old footer's 14.283 s was child-runner wall time. Host transport took 15.583 s and the contained native command took 5.248 s, including startup and exit. Roughly 9.035 s of the child interval fell outside that command. The old 7.681 s setup timer included binary staging, proof checking, workspace copying, credential preparation and initial sandbox setup. Workspace copying alone took 2.313 s for 98 files. The old summed overhead double-counted some of those intervals.

Run `1fb770fae3cf48b2a07e2d981bcc3b3e` was a separate three-character prompt, 10.806 s child wall and 2,797 input tokens. Run `0d319490dfa3446386bf134177e80ed2` was a repository status question, 27.898 s child wall and 43.236 s host transport, with three reads. Neither supplies greeting timings. The native Windows 2.9 s observation remains a separate, unmatched measurement.

There was no retained historical TUI trace. A deterministic Textual test reproduced the same symptom with final-only text. Completion could save the answer and render the footer while the child body still showed its placeholder. Rendering now reconciles the final answer, retries after mount when needed and flushes before measuring visibility. The test also checks one-word, one-event, multi-event, and persisted replies. The parser test checks split-secret tail redaction. The transcript uses native events and gained no simulated text animation.

## Consecutive greeting isolation, December 12, 2026

The two latest receipts before this fix are SQLite `7d40cb93767942e79d8b8b76f226301c` / WSL `f63a15fd0a8c4683b86b3fceb311f86f` (23,949.65 ms UI) and SQLite `376bd5fcd1e8491885e0dc6cb9b81e7f` / WSL `610d1c8832564fc8bff4ee35f84c33af` (17,306.17 ms UI). The second turn was not a cheap greeting: the previous-session handoff was still appended for a conversational task, so the runner staged 113 repository files in 3,806.22 ms and the model made two `read` calls. Input tokens rose to 7,515 from 2,365. The handoff accounted for 681 prompt characters.

Conversational turns now return only the bounded security and reply-style wrapper. They never append the portable handoff, project memory, skills or workspace references, regardless of prior history. The provider receives an explicit `workspace_free` flag, and the runner requires an exact conversational wrapper before it uses the empty workspace. A subsequent substantive prompt returns to the normal prompt, handoff and snapshot path.

| Model-free check | Observed |
| --- | ---: |
| Greeting prompt size / handoff characters | 238 / 0 |
| Greeting context assembly, Windows / WSL | 0.2–0.3 ms / 4–6 ms |
| Greeting workspace staging | 0 files, 3.8 ms |
| Repository snapshot for a substantive turn | 116 files, 1,219 ms |
| Runtime cache verification after the stat marker, existing / isolated warm | 41 ms / 143 ms |
| Fresh isolated runtime cache rebuild | 5,120 ms |
| Verified OpenCode executable reuse / uncached copy | 10 ms / 2,879 ms |
| OpenCode proof fingerprint, warm | 114 ms |

The executable and runtime caches reuse a full SHA-256 only while the complete stat identity is unchanged; any mismatch falls back to content verification. The runtime cache also keeps one-owner, no-symlink, link-count and mode checks. These numbers are component measurements from `scripts/benchmark_perf.py`; they are not a new end-to-end model run. In particular, the warm executable reuse removes a repeated 215,845,040-byte hash, and the greeting path removes the 113-file snapshot that caused the second receipt's read-driven answer.

The corresponding regressions pass in both environments: consecutive greetings with a handoff keep zero sources and the empty workspace; `thanks` also remains workspace-free; a following substantive prompt injects the handoff and snapshots again; and a mocked provider receives `workspace_free` only for the conversational turns. The full suite is 103 tests on Windows (13 skips) and 103 in WSL (5 skips).

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
wsl -d Ubuntu-24.04 --cd $PWD.Path --exec /usr/bin/python3 -m unittest discover -s tests
wsl -d Ubuntu-24.04 --cd $PWD.Path --exec /usr/bin/python3 scripts/benchmark_perf.py
```


## Timing schema 2

| Field | Boundary |
| --- | --- |
| `submit_to_report_ms` | Host monotonic submit to assembled report before its SQLite write. Standalone `duration_seconds` uses this boundary. |
| `first_visible_text_offset_ms`, `end_to_end_ui_ms` | Host submit to refreshed, visible assistant body and to refreshed completion. Saved separately for the TUI. |
| `backend_wall_ms`, `host_wall_ms`, `runner_wall_ms` | Nested host adapter call, WSL transport, and child runner durations where instrumented. |
| `native_cli_wall_ms` | Contained command launch through process exit. This includes native startup and CLI overhead. |
| `provider_dispatch_to_completion_ms` | Observed Codex app-server turn dispatch to successful completion. One-shot OpenCode leaves this null because its JSON output has no reliable dispatch boundary. |
| `first_native_event_offset_ms`, `first_native_text_offset_ms` | Relative to the WSL event collector start. |
| `native_text_span_ms` | First to last observed native assistant text. A single completed answer event yields zero. |
| `orchestration_overhead_ms` | Host submit-to-report duration minus one nested native command or native turn duration, when both intervals are valid. Excludes SQLite commit and display. |
| `runtime_prepare_ms`, `runtime_verify_ms` | Runtime preparation and its nested manifest verification. `runtime_cache_status` distinguishes verified hits and rebuilds. |
| `binary_staging_ms`, `proof_check_ms`, `workspace_copy_ms`, `ledger_setup_ms`, `sandbox_setup_ms`, `admission_acquire_ms`, `cleanup_ms` | Separate OpenCode preparation stages. Sandbox setup is proxy creation and wrapper preparation. The command timing includes actual bubblewrap startup. |

The TUI footer reports UI wall time and `/perf [run id]` reads the project-scoped schema-2 report. Historical receipts preserve the original fields. The benchmark observes text and native status only. Pricing and provider-side inference time are unavailable.

## Local measurements

These are single model-free measurements on December 12, 2026. The WSL runner used Ubuntu-24.04 as `aethel`. The Windows TUI used the existing `.venv`.

| Component | Measured |
| --- | ---: |
| Running WSL invocation, `/bin/true` from Windows | 615 ms |
| Fresh Linux runtime cache / subsequent verified hit | 6,992 ms / 62 ms |
| Existing Linux runtime cache hit in the same profile | 79 ms |
| Existing cache verification in a separate cold-I/O probe | 2,956 ms, still a verified hit |
| Copy 215,845,040-byte binary from Windows mount / verify and reuse private Linux binary | 5,087 ms / 386 ms |
| Repository snapshot / exact greeting workspace | 2,251 ms and 98 files / 4 ms and zero files |
| Model-free gate creation and reservation before the isolated ACP probe | 64 ms and 5 ms |
| No-network sandbox wrap and native process spawn in the first ACP probe | 756 ms and 1 ms |
| Cached Windows provider picker / cached 151-model picker | 170 ms / 111 ms |
| Windows fixture run with context and SQLite / 500 parsed native deltas | 26 ms / 929 ms |

The first ACP probe also observed 2,308 ms through initialization and 1,313 ms for session creation. The subsequent isolated run confirmed protocol 1, selected the exact free model and Plan mode using `session/set_config_option`, and opened a second session in the same process in 20 ms. The probe sent zero prompt requests. Physical cold WSL boot was not measured. The large variation on cache hits and proof hashing makes these component observations unsuitable for predicting a live greeting's wall time.

## Persistent backend status

The installed WSL and pinned Windows OpenCode binaries are 1.19.6. The Windows PATH binary reports 2.4.2. Both pinned binaries listed the selected model with zero input and output prices through `models opencode --verbose` in credential-free temporary homes. Recheck the WSL catalog before a live test. The free listing does not guarantee service availability or remaining quota.

OpenCode 1.19.6 successfully negotiated ACP over stdio in a disposable, networkless bubblewrap sandbox. The maintained run path remains bounded one-shot. An offline `AcpSessionController` now owns exact-scope private transport reuse: completed turns keep one worker, while cancellation, deadlines, crashes, workspace invalidation and idle expiry close it before any reuse. It admits only at `session/prompt` through the existing durable gate and never retries after dispatch. Deterministic fixtures cover session reuse, scope drift, active cancel, deadline, post-dispatch crash and idle cleanup; a real POSIX `PrivateAcpStdio` worker test confirms two turns reuse one process and close reaps it. The controller has no daily-routing entry. Native OpenCode wiring, the live internal-endpoint boundary and warm workspace invalidation still need their own model-free checks.

The earlier deterministic suite exercised dispatch acknowledgment, prevention of duplicate dispatch after acknowledgment, and idle cleanup. The current interactive route disables the previous one-shot fallback.

## Approved live comparison

Plan digest `1321e235c81eeaac49a4779a9f96c58df0205cef2c8d40ea3c0fc414aa6fb6fa`. The file is `.aethel/phase4-plans/performance-opencode-1321e235c81eeaac49a4779a9f96c58df0205cef2c8d40ea3c0fc414aa6fb6fa.json`. The plan uses at most one acting start, zero editors, a fresh TUI session, the exact free-tier model, an empty read-only workspace, a fixed Plan policy, and no Aethel retries or fallback. It compares WSL native command wall time with Aethel UI and host wall time from the same dispatch. This controls prompt, process, account scope, tools and workspace without running the model twice. The unmatched Windows PATH comparison and the warm ACP arm are deferred. This digest was used for the single approved turn. The live authorization is spent.

### Live result

The approved fresh Windows Textual session submitted `hi` at `2026-12-12T10:29:06.961494Z`. It used the production TUI through Textual's terminal driver test harness, with no provider fixture. SQLite run `1081c24f9e824238bd83a32fa4a81f6a` and WSL receipt `aa929487480b48668daf64243d982801` completed. The captured terminal contained the entire 124-character SQLite answer on two lines, with matching text after display whitespace normalization. No placeholder remained. The footer named OpenCode and the exact approved model.

| Measurement | Observed live |
| --- | ---: |
| Submit to first visible assistant text | 18,895.92 ms |
| Submit to final refreshed UI | 19,349.07 ms |
| Submit to assembled host report, before SQLite commit | 19,330.20 ms |
| Provider readiness | 6,007.48 ms |
| WSL transport / nested WSL runner | 12,851.14 ms / 12,044.18 ms |
| Native command lifetime | 5,977.77 ms |
| First native text offset from collector creation | 6,489.23 ms |
| Runtime preparation / nested cache verification | 1,040.81 ms / 974.55 ms |
| Verified executable preparation | 3,075.27 ms |
| Empty workspace preparation | 3.78 ms |
| Sandbox wrapper preparation | 577.53 ms |
| Ledger creation / admission acquisition | 92.61 ms / 19.52 ms |
| Runner cleanup | 367.46 ms |
| SQLite run commit / subsequent display timing commit | 5.79 ms / 5.76 ms |

The host submission-to-report interval outside the nested native command was 13,352.43 ms. The comparable WSL child runner went from 14.283 to 12.044 seconds, a reduction of 2.239 seconds. The interval inside that runner outside the native command went from 9.035 to 6.066 seconds, a reduction of 2.969 seconds. Native command lifetime rose by 0.729 seconds and the model produced 124 characters versus 35. Host transport fell from 15.583 to 12.851 seconds. The old run has no matching refreshed UI time, so the current 19.349 seconds does not establish a user-facing speedup. The 2.9-second Windows native observation remains unmatched.

The live cache was a verified hit, but readiness, executable verification, and runtime verification remained substantial. The turn staged zero files and made zero observable tool calls. One acting lease completed and closed. Zero editors or additional starts occurred. OpenCode used the verified free-tier model and no credentials or metered fallback. Catalog pricing was verified immediately before dispatch. Provider-side inference time and actual provider billing statements were unavailable. The WSL receipt matches SQLite, and the completed lease was held for 6.356 seconds. The proxy allowed two requests to `opencode.ai` and denied three requests to `models.opencode.ai` and one to `registry.npmjs.org`.

A follow-up model-free ACP check verified a hidden sibling project, a read-only snapshot, and blocked host loopback in the sandbox. An idle cancel notification left the other ACP session usable. Closing stdin exited the process with code 0 in 64 ms. A separate real ledger fixture denied duplicates, post-release replay, editor admission and expired admission. No prompt RPC was sent. The offline `AcpSessionController` now covers admission at the prompt boundary, active cancellation, deadline propagation, no retry after dispatch, workspace invalidation and idle cleanup with deterministic transports. A live native turn and warm reuse against the real OpenCode endpoint remain unverified and are not approved.

The terminal capture, SQLite state, verification and timing reports are under `.aethel/live-performance/1321e235c81eeaac49a4779a9f96c58df0205cef2c8d40ea3c0fc414aa6fb6fa/`. Run the commands below to reproduce offline measurements. Building the immutable plan has no execution path and does not renew authorization.

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_perf.py
wsl -d Ubuntu-24.04 --cd $PWD.Path --exec /usr/bin/python3 scripts/benchmark_perf.py
.\.venv\Scripts\python.exe scripts\benchmark_perf.py --plan-opencode
```

