# Autonomous PR Reviewer & Architecture Auditor

AI-powered web application integrated with GitHub to automatically analyze Pull Requests (`opened` and `synchronize`), inspect repository context, detect bugs, security vulnerabilities, code quality, and architecture issues, validate findings against commit SHA & diff positions, publish inline PR comments, and display review history on a web dashboard.

---

## Architecture Overview

- **Backend API** (`backend/`): Python 3.13 + FastAPI (Modular Monolith)
- **Background Queue & Worker**: Redis + ARQ (`arq app.workers.settings.WorkerSettings`)
- **Database**: PostgreSQL 16 + SQLAlchemy 2.0 (async) + Alembic migrations (8 core tables)
- **Repository Intelligence**: Unified diff parser (`unidiff`) + Tree-sitter JS/TS AST parser + structural import/dependency context builder
- **Static Analysis Engine**: ESLint + TypeScript Compiler (`tsc`) + Semgrep + built-in deterministic rules
- **AI Review Engine**: Provider Abstraction (`LLMProvider` interface) with Google Gemini (`gemini-3.5-flash-lite`), anti-prompt-injection framing (`<untrusted_repository_code>`), Pydantic structured output, and a 7-layer `FindingValidator`
- **Frontend Dashboard** (`frontend/`): Next.js 15 (App Router) + TypeScript + Tailwind CSS + `react-diff-viewer-continued`

---

## MVP Scope & Limitations

### Included in MVP
- **Git Provider**: GitHub (OAuth login, PAT/OAuth token encrypted at rest with Fernet, HMAC SHA-256 webhook verification)
- **Webhook Triggers**: `pull_request` events for `opened` and `synchronize` (plus manual trigger from dashboard)
- **Supported Languages**: JavaScript (`.js`, `.jsx`, `.mjs`, `.cjs`) and TypeScript (`.ts`, `.tsx`, `.mts`, `.cts`)
- **Commit-Bound Reviews**: Every review and inline comment is pinned to a specific `head_sha` and re-verified before publishing
- **Idempotency**: Atomic `delivery_id` deduplication on `webhook_events` and unique published-comment enforcement per finding

### Out of Scope (Initial Version)
- Automatically editing or committing fixes to source code
- Automatically merging Pull Requests
- Multi-language support beyond JavaScript/TypeScript
- Semantic vector retrieval (`pgvector`) — planned for post-MVP

---

## Local Development Setup

### 1. Prerequisites
- Python 3.12+ (`backend/.venv`)
- Node.js 20+
- Docker Desktop (for PostgreSQL 16 and Redis 7)
- `ngrok` (optional, for testing live GitHub webhooks locally)

### 2. Environment Variables
```bash
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```
Generate security keys:
```bash
python3 -c "import secrets, base64, os; print('SECRET_KEY=' + secrets.token_urlsafe(32)); print('TOKEN_ENCRYPTION_KEY=' + base64.urlsafe_b64encode(os.urandom(32)).decode())"
```
Fill in `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_WEBHOOK_SECRET`, `GEMINI_API_KEY`, and `GEMINI_MODEL=gemini-3.5-flash-lite`.

### 3. Start Infrastructure & Run Migrations
```bash
docker compose up -d postgres redis
cd backend
.venv/bin/alembic upgrade head
```

### 4. Start Services
```bash
# Terminal 1 — FastAPI Backend
cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

# Terminal 2 — ARQ Background Worker
cd backend && .venv/bin/arq app.workers.settings.WorkerSettings

# Terminal 3 — Next.js Frontend
npm --prefix frontend run dev
```
- Frontend Dashboard: `http://localhost:3000`
- Backend Swagger Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/v1/health`

---

## User Guide

1. **Sign In**: Open `http://localhost:3000/login` and click **Continue with GitHub**.
2. **Connect Repository**: Go to **Repositories**, enter `owner/repo` (e.g. `developer01/payment-api`), and click **Connect**.
3. **Configure GitHub Webhook**: In your GitHub repo **Settings → Webhooks**, add:
   - Payload URL: `https://<your-domain-or-ngrok>/api/v1/webhooks/github`
   - Content type: `application/json`
   - Secret: matching `GITHUB_WEBHOOK_SECRET`
   - Event: `Pull requests`
4. **Open a PR**: Push changes to `.js` or `.ts` files. Validated findings are posted as inline PR comments on GitHub and displayed in **Overview**, **Pull Requests**, **Review Detail** (with diff viewer), and **Findings**.

---

## Testing, Security & AI Evaluation

```bash
# Backend lint, security scan, and full pytest suite (unit, API, integration, E2E, security)
backend/.venv/bin/ruff check backend/app backend/tests backend/alembic evaluation/scripts
backend/.venv/bin/bandit -r backend/app -ll
backend/.venv/bin/pytest backend/tests -v

# AI & Static Analysis baseline evaluation (Precision, Recall, F1, FPR)
backend/.venv/bin/python evaluation/scripts/run_eval.py

# Production smoke test
backend/.venv/bin/python backend/scripts/smoke_test.py --base-url http://127.0.0.1:8000

# Frontend checks
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test -- --run
```

For production hosting, HTTPS, secret management, monitoring, and PostgreSQL backup/recovery instructions, see [docs/deployment.md](docs/deployment.md).
