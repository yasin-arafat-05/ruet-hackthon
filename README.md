# ruet-hackthon — Night Watch

FastAPI service for RUET CSE Fest 2K27 Mission 01 (`problem.md`). Judging summary: [JUDGING.md](JUDGING.md).

Night Watch is a real-time fraud rule engine: every bank event goes to `POST /decide` and gets one decision.

| Module | Role |
|---|---|
| `app/main.py` | HTTP layer: JSON parsing, validation, session lookup |
| `app/validation.py` | 400 error codes (§8.4) |
| `app/engine.py` | Per-night state: seq-order buffer + gap timeout, ledger, holds, freezes, verdicts, decision pipeline (§10.2) |
| `app/compiler.py` | English rule text → JSON rule with the Claude API (cached by text in memory + Redis) |
| `app/rules.py` | Condition operators and ruleset evaluation |
| `app/facts.py`, `app/keywords.py` | Built-in facts and the 49 features of the keyword table |

Test rubric per judging dimension: [RUBRIC.md](RUBRIC.md).

**AI tools used:** Claude Code (coding assistant); an LLM compiles the English rules at runtime: DeepSeek `deepseek-flash` in production (`LLM_PROVIDER=deepseek`), Claude API `claude-opus-5-5` as the alternative (`LLM_PROVIDER=anthropic`).
**Libraries and services:** FastAPI, Uvicorn, anthropic, httpx, redis-py, asyncpg, pytest, ruff; PostgreSQL, Redis, nginx, Docker, Let's Encrypt / certbot; DeepSeek API (optional, for testing the rule compiler).

## Stack

| Service | Image | Role |
|---|---|---|
| `app` | built from `Dockerfile` (GHCR in prod) | FastAPI, `/health`, `/decide`, `/ready`, `/version` |
| `postgres` | `postgres:16-alpine` | Audit log of every answered event (`decisions` table) |
| `redis` | `redis:7-alpine` | Idempotency cache `(session_id, seq) → response` |
| `nginx` | `nginx:1.27-alpine` | TLS termination, reverse proxy (`nginx.conf`) |
| `certbot` | `certbot/certbot` | Let's Encrypt renewal |
| `grader` (profile) | `python:3.12-slim` | Replays Night 0 the way the judge does |

## Local

```bash
docker compose up -d --build --wait app postgres redis
curl localhost:8000/health
python3 scripts/replay_night.py problem_set/Night_Watch_Night_0.json
pip install -r requirements-dev.txt && pytest -q && ruff check .
```

## CI/CD (`.github/workflows/ci-cd.yml`)

GitHub Actions runs on every push and PR. Each stage runs only if the previous one passes:

```
test → integration → publish (main only) → deploy (main only)
```

| Stage | What it does |
|---|---|
| `test` | Lint (`ruff`) + unit tests (`pytest`) |
| `integration` | Builds the image, starts app + Postgres + Redis with Docker Compose, runs integration checks |
| `publish` | Pushes the image to GHCR, tagged with the commit SHA and `latest` |
| `deploy` | SSH into the Azure VM, pull the image, restart, then check `https://…/version` shows the deployed commit |

**Unit tests** (`tests/`, 125 tests, no DB or API key needed; full list in [RUBRIC.md](RUBRIC.md)):
- Validation: every 400 error code
- Idempotency: duplicates, `409 PAYLOAD_MISMATCH`
- Out-of-order: reordering, gap timeout, `409 STALE_SEQ`
- Ledger: debits, holds, verdicts, internal transfers, freeze, hold capacity
- Rule engine: every operator, missing-fact rules, priority, stop, default
- Facts: all feature kinds and built-in facts
- Concurrency and isolation: rush hour, parallel nights
- Night 0 end to end

**Integration tests** (real stack in Docker):
- `/health` and `/ready` (Redis + Postgres connected)
- Night 0 replay (`scripts/replay_night.py`): sends every event the way the grader does and compares each answer field by field

### One-time server setup (Azure VM)

```bash
# on the VM: install docker + compose plugin, open ports 80/443 in the NSG
mkdir -p ~/nightwatch && cd ~/nightwatch
# copy .env.example -> .env and fill in values (push once first so CI copies the compose files)
./scripts/init-letsencrypt.sh      # gets the first certificate
docker compose up -d
```

GitHub → Settings → Secrets → Actions: `VM_HOST`, `VM_SSH_KEY` (private key), `VM_USER` (optional, default `azureuser`).
Also create an environment named `production` (you can add required reviewers there).
