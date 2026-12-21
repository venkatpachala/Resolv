# Validation record — 20 October 2026

These results apply to the local, uncommitted working tree. They are not a record of a live deployment or of a completed GitHub Actions run.

| Check | Result |
| --- | --- |
| Full Python suite | 168 passed |
| Free deployment configuration and safety tests (included above) | 19 passed |
| Frontend TypeScript check | Passed |
| Frontend test suites | 252 passed, 4 optional documentation checks skipped |
| Standalone Nitro Node production build | Passed; entry `.output/server/index.mjs` |
| Production Node browser journeys | Passed; 6 journeys, no browser errors |
| Development Vite browser journeys | Passed; same 6 journeys, no browser errors |
| Python dependency audit with Python 3.12 | No known vulnerabilities reported |
| Docker Compose configuration validation | Passed with Compose v5.1.4 |
| Linux deployment script syntax and LF line endings | Passed |
| Workflow YAML and Git whitespace validation | Passed |
| Pinned Ollama/Caddy registry manifests | Tags exist; Linux amd64 and arm64 manifests available |

Browser journeys covered signup, PDF ingestion, customer chat with a source citation, operator takeover/reply, resolution and unauthenticated access denial. The API/database were real local processes, using an isolated SQLite fixture and deterministic model doubles. This does not evaluate local Ollama response quality, PostgreSQL behavior, merchant integrations or CPU inference latency.

The Docker Linux daemon was unavailable on this Windows machine (`dockerDesktopLinuxEngine` pipe missing). Therefore the new images and full Compose stack were **not built or executed locally**. The workflow contains a separate real PostgreSQL container integration job and a complete container startup/transport check, but those need an actual Actions run after the user commits and pushes. An image manifest confirms platform availability, not successful application execution on ARM.

No cloud account exists yet. No VM, DNS entry, TLS certificate, GitHub deployment secret or billable resource was created. No commit, push or PR was made. Host reboot recovery, failed-release rollback, backup decryption/restoration, off-host backup transfer and real-model performance still need verification on the actual host before accepting users. Follow the [deployment guide](README.md) for that setup and verification.
