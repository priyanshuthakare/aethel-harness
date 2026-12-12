# Upstream dependencies

| Project | Verified commit and version | License and compatibility |
|---|---|---|
| [OpenAI Codex](https://github.com/openai/codex/tree/rust-v0.177.1) | `68bee04c62461278e97c4b88a9b04770aaa8539b`, CLI 0.177.1 | Apache-2.0. Native Windows CLI, ChatGPT auth and JSONL execution verified. |
| [Hermit](https://github.com/Infini-AI-Lab/hermit/tree/8281daebf1f6af8b9531d13495926bf3fb9d7e3a) | `8281daebf1f6af8b9531d13495926bf3fb9d7e3a`, hermit-harness 0.2.0 | Apache-2.0. Python 3.12+. Runtime imports POSIX fcntl. |
| [Google Harness²](https://github.com/google-research/harness2/tree/1cfe254e8d25b15f37048c3730134686abe60335) | `1cfe254e8d25b15f37048c3730134686abe60335`, harness2 0.1.0 | Apache-2.0. Python 3.12 and 3.13. Exact pin from Hermit’s method group. |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/tree/ddefc45fbc7f8e46dd73185e68295696d1297887) | `ddefc45fbc7f8e46dd73185e68295696d1297887`, 0.1.6-alpha.2 | MIT. Source Node ^22.19.0 or >=24.0.0. Existing checkout inspected. |

Hermit’s open roadmap and benchmark agent refactor affect future integrations. Harness² has tracked reliability concerns around timed-out child processes and environment filtering. The offline container clears the host credential boundary and limits an invocation to fixed trusted demos. [Hermit roadmap](https://github.com/Infini-AI-Lab/hermit/issues/37) · [Hermit refactor](https://github.com/Infini-AI-Lab/hermit/issues/122) · [Harness² process cleanup](https://github.com/google-research/harness2/issues/236) · [Harness² environment filtering](https://github.com/google-research/harness2/issues/219)

DeepSeek’s Cordis runtime exposes an agent service driven by the agent-loop plugin, durable session events, separate tool and context services, optional compaction and an SDK JSON-RPC server. Its packaged Python runtime advertises Windows x64 wheels and requires explicit DSH_HOME. Use a separate SDK backend with its own documented authentication. Codex subscription and cross-provider adapter compatibility remain unverified.
