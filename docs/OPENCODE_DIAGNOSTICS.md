# OpenCode 1.19.6 diagnostic

The latest live timeout is narrowed to the real Zen inference path. The retained receipt established allowed CONNECT requests and a native process that emitted zero events. It did not establish whether the inference connection negotiated TLS, whether Zen received the POST, or whether Zen returned HTTP headers or SSE. The expired validation and its conditional builder remain on hold.

## Model-free evidence

The pinned Windows and Linux binaries used the exact DeepSeek Flash model identifier, a disposable home, a synthetic credential and a local TLS endpoint. The fixture recorded the bytes of each JSON upload and emitted separate SSE chunks. Only the local fixture tunnel was allowed in the synthetic proxy arms. Certificate verification stayed enabled.

| Native path | Whole fixture wall time | Result |
| --- | ---: | --- |
| Windows CLI, native loopback | 8.95 s | Complete answer, three native events |
| WSL CLI, native loopback | 10.43 s | Complete answer, three native events |
| WSL CLI, Hermit CONNECT proxy | 2.94 s | Complete answer, three native events |
| WSL CLI, Bubblewrap and Hermit proxy | 2.73 s | Complete answer, three native events |
| WSL ACP, Bubblewrap and Hermit proxy | 2.66 s | Owned session, three updates, complete answer |

All native fixture paths used ordinary JSON uploads and received streaming SSE. The fixture observed two POSTs per turn. Windows and WSL uploaded different envelope sizes, and these single-run startup timings include different native paths. They do not measure inference or establish performance parity.

The production allowlist remained exactly scoped to Zen. A separate credential-free GET of the public model metadata endpoint returned HTTP 200, JSON and no redirect in Windows, WSL, through the production proxy, and inside production-mode Bubblewrap. All four negotiated validated TLS 1.3. Elapsed times were 729, 760, 947 and 808 ms, respectively. The in-sandbox probe saw equal HTTP and HTTPS proxy variables, no ALL_PROXY, and NO_PROXY restricted to loopback. The disallowed CONNECT returned 403. The refreshed probe also denied direct host loopback and confirmed the absence of a default IPv4 route. Hermit's proxy allows up to 30 seconds for its connection and 600 seconds for an idle relay wait. Aethel's shorter turn deadline is enforced separately.

The temporary native files and debug stream identified a background dependency installation failure for the URL-encoded @opencode-ai/plugin package on registry.npmjs.org. The pinned configuration code starts that installation as a background task when loading directories, including on fresh-home startup. The pinned provider code bundles the OpenAI-compatible SDK. Denying npm did not prevent either native transport from initializing the SDK, sending both synthetic requests, receiving SSE or rendering the complete answer. Leave npm blocked. There is no evidence that provisioning the plugin dependency would fix the live timeout. [Pinned config loader](https://raw.githubusercontent.com/anomalyco/opencode/v1.19.6/packages/opencode/src/config/config.ts) · [Pinned provider implementation](https://raw.githubusercontent.com/anomalyco/opencode/v1.19.6/packages/opencode/src/provider/provider.ts)

## Upstream comparison

- OpenCode #60399 reports a fragmented post-quantum TLS ClientHello on a different 2.2.2 installation and network. A successful public GET from Python does not exercise Bun's ClientHello to the inference route. Treat this as a hypothesis for the real connection, with no pinned-runtime reproduction and no identified upgrade proven to fix this case. [Issue](https://github.com/anomalyco/opencode/issues/60399)
- OpenCode #31319 concerns an npm proxy agent patch mismatch on plugin installs. The 1.19.6 source already targets the corrected 4.0.2 dependency, and the fixture logged an intentional registry denial. [Fix](https://github.com/anomalyco/opencode/pull/31373) · [Pinned build manifest](https://raw.githubusercontent.com/anomalyco/opencode/v1.19.6/package.json)
- OpenCode #43007 describes a TUI stream with an established upstream request and a subsequent successful request. The retained Aethel receipts do not establish an upstream connection stage. [Issue](https://github.com/anomalyco/opencode/issues/43007)
- Bun #33918 targets streaming *request bodies* on Bun 1.3.14 through an HTTPS CONNECT tunnel. The upstream fix landed for 1.4.0, and the pinned OpenCode tag declares Bun 1.4.4 as its build toolchain. The fixtures observed JSON requests, followed by working streamed responses. [Bun issue and fix](https://github.com/oven-sh/bun/issues/33918)

## Final request-count verification

The socket fixture counted received HTTP inference POSTs. The pinned native CLI and ACP each received one prompt per case in production-mode Bubblewrap with a proxy limited to the synthetic TLS endpoint. The fixture never contacted Zen.

| Scenario | CLI POSTs | ACP POSTs | Outcome |
| --- | ---: | ---: | --- |
| Success, title disabled | 1 | 1 | Complete synthetic answer |
| Permanent HTTP 400 | 1 | 1 | Failed, no answer |
| First response HTTP 503 | 2 | 2 | Native retry succeeded |
| Active cancellation | 1 | 1 | CLI interrupted; ACP cancel sent and process reaped |
| Deadline during delayed response | 1 | 1 | No answer; runner terminated the CLI and the fixture reaped ACP |
| Success, title enabled | 2 | 2 | Complete synthetic answer and one auxiliary POST |

Aethel now disables OpenCode's native title agent in the shared CLI and ACP configuration. Aethel's existing session list derives its label locally from the saved objective. The title change removes the verified auxiliary call, but the HTTP 503 case shows that one native turn can exceed one inference POST even with the title disabled. No supported switch was established for the pinned session processor's retry policy. The SDK retry setting in the pinned source is separate from that policy. An admission counts a turn, and the production TLS tunnel exposes CONNECT rather than the HTTP requests inside it. Real provider request counts and subscription consumption remain unknown. [Pinned session processor](https://raw.githubusercontent.com/anomalyco/opencode/v1.19.6/packages/opencode/src/session/processor.ts) · [Pinned LLM client](https://raw.githubusercontent.com/anomalyco/opencode/v1.19.6/packages/opencode/src/session/llm.ts)

The finalized comparison is deliberately blocked. Arm A uses matching native WSL outside Aethel's sandbox and requires an independently restricted credential-free environment. Arm B uses the production Aethel sandbox. Both require a verified hard limit of one inference POST per arm. The plan also distinguishes stages the native diagnostics can prove from unavailable TLS and application-layer measurements. The plan file is `.aethel/phase4-plans/opencode-native-vs-aethel-diagnostic.json` and its SHA-256 is `abba43a6e5ce2055ac4d6e2307761b545c6947c06c62a1231865a822e2f8b4be`. No live approval was requested or used.

The existing Codex handoff specification still has file SHA-256 `187198a56b19332d106f1c8651ccea86415bf58435e8878d0074c5dbab9a3922`. The inert planner-to-builder regression checks that a failed planner closes its lease and leaves the builder undispatched, alongside stale-base rejection and exact patch approval, local validation and rollback. Local admission limits apply to turns. The cached specialist inventory only contains the prior Sol Medium fallback, so no specialist was enabled. Antigravity retains its existing block.

Repeat the local request matrix from the repository with `wsl -d Ubuntu-24.04 --user aethel --exec /usr/bin/python3 .aethel/opencode-root-probe.py --npm-only --supervised --matrix`. The sanitized receipt is `.aethel/opencode-request-matrix.jsonl`.

The current OpenCode isolation proof passed with fingerprint `6f2621f63ffdc2b50b18ae7edec80ce3457814ed3088d96e09fcd44b76e4cc39` and zero model sessions. The first refresh hit its deadline while the fixtures were running. The sequential recheck passed.

## Previous diagnostic pass

The refreshed OpenCode proof is `f841a2cb5e8ef12c3a26572079a171c2d49f096f97d921d49eecfa5dc2b18d03`. The shared subprocess diagnostic hook also required a model-free Codex proof refresh, which passed with `658d6fb44dc8a46376cbb13f1ed0f4ee2c28b0d8da45c7d2edd3dc63f5b0fce9`. Both consumed zero model starts. The inert ACP trace retained stage labels including a transient stream error before successful completion, so a debug error alone cannot establish task failure.

The superseded paired draft was `.aethel/phase4-plans/opencode-native-vs-aethel-diagnostic.json` with SHA-256 `8962f187f0d03c28ddaf4c6198aed8ba046fde00da3028df9504b84991698dc0`. The two synthetic POSTs per prompt must be accounted for before approval. Aethel counts admitted turns, and that count does not by itself bound native HTTP inference requests. The pinned title generator calls the small-model stream for a fresh conversation. With the supported agent.title.disable setting applied only to the disposable fixture, CLI and ACP each sent one POST and returned the complete answer. The paired driver must bind that setting on both arms and verify the request budget under failures and retries. An executable source stat mismatch also correctly failed closed during a later WSL probe even though a full rehash matched the pin. Recheck the proof against the current mount before the live preflight. [Pinned title path](https://raw.githubusercontent.com/anomalyco/opencode/v1.19.6/packages/opencode/src/session/prompt.ts) · [Pinned agent settings](https://raw.githubusercontent.com/anomalyco/opencode/v1.19.6/packages/opencode/src/agent/agent.ts) It carries no authority to run a live turn.

Capture fixed native stage labels from OpenCode's native logs and its debug stderr before cleanup. File evidence is bounded, checked with no-follow opens, and limited to regular owner files without hard links. ACP excludes older file offsets and discards raw debug stderr. Stage labels are diagnostic evidence and have no role in authorization or task acceptance. No proxy, runner lifecycle, transport preference or model qualification policy changed.

The previous design proposed a single, separately approved pair with the pinned WSL native command as an isolated baseline and the equivalent Aethel one-shot path as the intervention. Both retain the same verified outer policy, exact Zen egress, credential-free bundled catalog, empty workspace, Plan profile, prompt, pinned free model and deadlines. Record native process startup, the debug stage after provider initialization, first text, and proxy metadata and lease closure. Inspect failures against the stage evidence before attributing any delay to the provider. A public metadata GET is not a live baseline, and a native baseline without an appropriate security boundary is ineligible. The builder approval is independent and remains unused.

Sanitized JSONL, proof receipts, test output and a hashed copy of the changed files are in `.aethel/recovery/opencode-root-20261212/`. Repeat the reduced fixture from the repository with `wsl -d Ubuntu-24.04 --user aethel --exec /usr/bin/python3 .aethel/opencode-root-probe.py --npm-only --supervised --disable-title`. Run the production public metadata probe with `wsl -d Ubuntu-24.04 --user aethel --exec /usr/bin/python3 .aethel/opencode-public-route.py`.

