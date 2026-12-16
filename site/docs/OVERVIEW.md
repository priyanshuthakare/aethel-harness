---
title: What is Aethel?
summary: A Windows desktop and a terminal for providers, routing, memory, and bounded agent work.
type: concept
---

# One harness for your AI agents

Aethel Harness is a local orchestration layer for working with AI agents. The Windows desktop app is the graphical window. The terminal remains available from a checkout. Both bring provider selection, project-scoped memory, and bounded execution into one place.

The desktop installs as **Aethel** in its own program folder, profile, and home, so it can stay beside another desktop agent app. See [Windows desktop](/docs/DESKTOP).

## Providers and Smart Mode

Choose a provider and model from the terminal, or use Smart Mode to select an execution-qualified route for a task. Smart Mode considers task needs, cached capabilities, and current isolation proofs, and shows the reason for its choice. Try `/mode smart balanced`, `/route`, and `/capabilities` in the terminal.

Today, Smart Mode's qualified automatic route is persistent Codex Sol Medium. The bounded one-shot OpenCode Plan path is available manually when its provider and isolation requirements are satisfied. Antigravity is available for discovery only: execution remains blocked pending credential isolation. Provider availability and authorization depend on your setup. Autonomous multi-model orchestration and live cross-provider execution remain gated.

## A foundation for bounded work

Aethel combines its terminal and project memory with Hermit's sandboxed execution and Google's Harness&sup2; method for evaluating and improving agent harnesses. The project has verified their offline demos and run a bounded Harness&sup2; pilot; proposed adapter changes require separate evaluation and approval.

DeepSeek Harness has been studied as a potential future integration. It is not currently an integrated backend. See [upstream dependencies](/docs/UPSTREAM_DEPENDENCIES) for the pinned projects and [project state](/docs/PROJECT_STATE) for current verification and limitations.

## Start working

Follow [install and start](/docs/INSTALL), then explore [daily use](/docs/DAILY_USE). The provider checks and security boundaries are described in [security](/docs/SECURITY).
