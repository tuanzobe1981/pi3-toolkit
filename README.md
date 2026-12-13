# Pi 3B+ Toolkit

Repository for the Raspberry Pi 3B+ field toolkit (Trixie / armhf), Android Pi Connect, tests and release packaging.

Current deployed release: **09.1-R4** (per Codex deployment report, 2026-12-13).

[Offline Linux checks](.github/workflows/r4.yml) run on pushes and pull requests. See [R4 documentation](README-R4.md) and [Cloud setup](PROJECT_CONTEXT.md). Run bash ci/check.sh from an unprivileged Linux checkout after installing workflow dependencies. The repository contains example site bindings only. Never run deployment commands from a CI runner.

Do not commit API keys, SSH private keys, passwords, signing keystores, system backups or operational data.
