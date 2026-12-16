# Changelog

## 1.0.0b1 (unreleased Windows and WSL2 beta)

- Install from a private checkout with `python setup_beta.py install`. Check setup with `aethel doctor`. Remove the launcher with `python setup_beta.py uninstall`.
- Start in a project folder, resume or rename a stored session and see provider readiness in the opening screen. Discovery runs in the background.
- Continue a Codex conversation, preview routing and review Python and JSON proposals. Apply and rollback each require the matching full digest. Run isolated Python tests with `/test`.
- Bind the WSL isolation proof to the chosen installation and check the active identity. Rerun `aethel providers check codex` after updating covered code.
- Limit daily execution to Codex. OpenCode and Antigravity remain discovery-only.
- GitHub Actions packages a Windows launcher zip (`aethel-windows-launcher`) with a relocatable `aethel.cmd` and `install.ps1`.
- GitHub Actions packages an unsigned Windows desktop installer (`aethel-windows-desktop`) named Aethel, with the Aethel harness patches and the managed WSL runtime archive. The installer uses its own program folder, profile, logo, backend home, WSL and SSH home, `aethel` command, and backend port.

See [verification and limitations](docs/V1.md), [privacy](docs/PRIVACY.md) and [dependency notices](THIRD_PARTY.md). This version is a private candidate. No release has been published.
