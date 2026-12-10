# ruet-hackthon — Night Watch

FastAPI service for RUET CSE Fest 2K27 Mission 01 (`problem.md`). Judging summary: [JUDGING.md](JUDGING.md).

> The rule engine is still a **stub** (`app/main.py → decide_event`). This repo currently
> sets up the CI/CD, infra and contract skeleton.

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

**Unit tests** (`tests/test_api.py`, no DB needed):
- `/health` returns `{"status":"ok"}`
- Bad JSON → `400 MALFORMED_JSON`
- Missing field → `400 MISSING_FIELD`
- Unknown type / session → `400 UNKNOWN_TYPE` / `UNKNOWN_SESSION`
- Money and duplicates: credit, insufficient funds, a duplicate gets the same answer, a changed payload → `409 PAYLOAD_MISMATCH`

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
