# Third-party dependencies for the Windows beta

The repository owner has not selected a project license. These notices identify dependencies obtained separately during setup. They do not grant permission to distribute Aethel or a bundled installer. The first-party `@aethel/harness` package carries the same owner-pending notice in `packages/aethel-harness/LICENSE`.

## Terminal

Fresh environment metadata and license files for the packages in [uv.lock](uv.lock) identify these projects.

| Packages | Declared license |
| --- | --- |
| Textual 8.2.8 and Rich 15.0.0 (Will McGugan and contributors) | MIT |
| markdown-it-py 4.3.0, mdit-py-plugins 0.7.0, mdurl 0.1.2, linkify-it-py 2.2.0, platformdirs 4.14.10 | MIT |
| Pygments 2.21.0 | BSD-2-Clause |
| typing_extensions 4.16.0 | PSF-2.0 |

The installed distributions retain individual copyright notices and license texts under `.venv/Lib/site-packages`, including markdown-it notices.

## Runtime and tools

[Upstream revision records](integrations/hermit/upstream.lock.toml) identify OpenAI Codex 0.177.1, Infini-AI-Lab Hermit 0.2.0 and Google Research Harness2 0.1.0 as Apache-2.0. [Source links and revisions](docs/UPSTREAM_DEPENDENCIES.md) also list historical experiments.

Setup obtains the Linux x64 Codex package from npm or a user-supplied archive and stages Codex, its code-mode host and the supplied bubblewrap helper locally. The Docker build obtains a Python base image, Git, Hermit, Harness2 and transitive packages. Generated binaries, archives, images and installed environments are excluded from this source distribution. The recorded top-level licenses do not cover all included components. Check upstream notices and individual components, including bubblewrap, before considering binary redistribution.

Windows, WSL, the Linux distribution, Docker Desktop, Git, Python, uv, Node/npm and provider accounts are supplied by each user under their own terms. This inventory covers the terminal beta only.

## Desktop context package

The Windows desktop pins [context-mode](https://github.com/mksglu/context-mode) 2.2.20 from the npm package of the same name. The archive is `third_party/context-mode/context-mode-2.2.20.tgz`, SHA-256 `27bfd1075c810ed5c6b10586bc84f0ed21f1f40e3f53ae6557550e9e5a7320d3`. The license is Elastic License 2.0. The license text ships with the extracted package. Aethel uses the local MCP server, hooks, and CLI. It does not use the context-mode gateway.
