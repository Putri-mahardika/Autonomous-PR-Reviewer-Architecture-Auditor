<div align="center">
  <img src="frontend/public/pr-192.png" width="88" height="88" alt="Git branch and checkmark logo">
  <h1>Autonomous PR Reviewer &amp; Architecture Auditor</h1>
  <p>Review JavaScript and TypeScript changes on GitHub, follow findings across commits, and see when a fix clears the review.</p>

  <a href="https://github.com/Putri-mahardika/Autonomous-PR-Reviewer-Architecture-Auditor/actions/workflows/ci.yml"><img alt="CI on main" src="https://github.com/Putri-mahardika/Autonomous-PR-Reviewer-Architecture-Auditor/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://putri-pr-reviewer.vercel.app/api/v1/health"><img alt="Production API availability" src="https://img.shields.io/website?url=https%3A%2F%2Fputri-pr-reviewer.vercel.app%2Fapi%2Fv1%2Fhealth&amp;label=production%20API"></a>

  <p><strong><a href="https://putri-pr-reviewer.vercel.app/">Open live demo</a></strong> · <a href="#review-workflow">Review workflow</a> · <a href="#architecture">Architecture</a> · <a href="#local-development">Run locally</a> · <a href="#install-the-app">Install the app</a></p>
</div>

![Dashboard showing connected repositories, severity counts and review status for each commit](docs/dashboard.png)

*Dashboard preview using sample data. The live dashboard requires GitHub sign-in.*

## Review workflow

1. **Connect a repository.** Sign in with GitHub, [install the GitHub App](https://github.com/apps/putri-pr-reviewer/installations/new) on a test repository you own or administer, then enter `owner/repo` under **Repositories** and select **Connect**.
2. **Check existing PRs.** Open **Pull Requests** to sync open PRs, including those created before installation. Use **Refresh & Sync** to retry and **Run Review** to request an AI review on an imported PR. Importing alone does not publish comments. The webhook indicator records receipt of a PR event, not a continuous health check.
3. **Open a pull request.** The worker examines the diff, changed symbols and imports. It combines static checks with Gemini analysis to flag potential bugs, security risks and architectural issues.
4. **Inspect the evidence.** Validated findings appear on the relevant lines in GitHub. Open the review in the dashboard to inspect the diff, severity and commit history.
5. **Push a fix to the same PR.** GitHub sends a `synchronize` event and the worker reviews the new head commit automatically.

For example, suppose a first review reports two valid findings. After a fix, the bot can post this follow-up on GitHub.

> ✅ **AI Review Passed**
>
> All previously detected issues appear resolved in the reviewed changes.
>
> - Previous findings: 2
> - Current findings: 0
> - Resolved issues: 2
>
> Reviewed commit `ae3d7c2`.

The [pass check](backend/app/github/pass_review.py) compares the latest completed review of a different commit with the current PR head. The [worker](backend/app/workers/review_worker.py) withholds the message if files were skipped or truncated, findings were rejected, or the model omitted its findings list. A clean review is advisory. Developers remain responsible for testing, approving and merging changes.

## Architecture

```mermaid
flowchart LR
    GH[GitHub App] -->|Signed PR event| API[FastAPI]
    API -->|Queue job| Q[(Upstash Redis)]
    Q --> W[ARQ worker]
    W -->|Fetch diff and files| GH
    W --> A[Tree-sitter and static checks]
    A --> L[Gemini review]
    L --> V[Validate evidence and diff lines]
    V -->|Check head SHA and publish| GH
    W -->|Persist review and findings| DB[(Neon PostgreSQL)]
    API <--> DB
    UI[Next.js dashboard] -->|Same-origin API proxy| API
```

| Design decision | Why it matters |
| --- | --- |
| Verify webhook signatures and deduplicate delivery IDs | GitHub can retry a delivery without creating duplicate work for the same event. |
| Run analysis in a background worker | The webhook handler can acknowledge an event without waiting for model inference. |
| Check the head SHA before publishing | A new push can make an in-flight review stale. Comments stay tied to the revision that produced them. |
| Validate model output against the diff | A suggested finding needs supporting evidence and a valid location before it becomes an inline comment. |

Explore the [GitHub integration](backend/app/github/), [repository analysis](backend/app/analyzer/), [AI review service](backend/app/ai/) and [dashboard](frontend/app/dashboard/).

**Scope and privacy.** The reviewer targets JavaScript and TypeScript, including JSX and TSX. It does not edit code or merge PRs. Repository content may be sent to the configured model provider. Use a sandbox repository for the demo and only connect code you are authorized to share.

## Install the app

Open the [live app](https://putri-pr-reviewer.vercel.app/) and select **Install app**, or use the browser menu.

| Device | Installation |
| --- | --- |
| Mac with Safari on macOS Sonoma or later | File → Add to Dock → Add |
| iPhone or iPad with Safari | Share → Add to Home Screen → enable **Open as Web App** if shown → Add |
| Android with Chrome | Menu → Add to Home screen → Install |
| Desktop Chrome | Select the install icon in the address bar |

The [PWA](frontend/app/manifest.ts) opens directly to the dashboard in a standalone window. Reviews require a connection. The [service worker](frontend/public/sw.js) provides an offline retry page and does not cache API responses, OAuth data or private reviews.

## Local development

Use Python 3.12 or 3.13, Node.js 22 and Docker Compose. Run the following commands from the repository root on macOS or Linux.

### 1. Install dependencies

```bash
git clone https://github.com/Putri-mahardika/Autonomous-PR-Reviewer-Architecture-Auditor.git
cd Autonomous-PR-Reviewer-Architecture-Auditor
python3.13 -m venv backend/.venv
(cd backend && .venv/bin/python -m pip install -e ".[dev]")
npm --prefix frontend ci
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

### 2. Configure the GitHub App and model

Generate fresh values for the two keys below and copy them into `backend/.env`. Keep credentials and private keys out of Git and client-side variables.

```bash
backend/.venv/bin/python -c 'import secrets; print("SECRET_KEY=" + secrets.token_urlsafe(32))'
backend/.venv/bin/python -c 'from cryptography.fernet import Fernet; print("TOKEN_ENCRYPTION_KEY=" + Fernet.generate_key().decode())'
```

- Set `GITHUB_APP_ID`, `GITHUB_APP_SLUG`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` and `GITHUB_WEBHOOK_SECRET` in [the backend environment](backend/.env.example).
- Configure the app callback and `GITHUB_OAUTH_REDIRECT_URI` as `http://localhost:8000/api/v1/auth/github/callback`.
- For live events, expose port 8000 through an HTTPS tunnel. Set the webhook URL to `https://<tunnel-host>/api/v1/webhooks/github`, use the same webhook secret and subscribe to **Pull requests**. Grant access to read repository contents and write PR comments.
- Set `LLM_PROVIDER=gemini`, `GEMINI_API_KEY` and a supported `GEMINI_MODEL`. Match the PostgreSQL credentials in `DATABASE_URL` to the root `.env`.

### 3. Start the services

```bash
docker compose up -d --wait postgres redis
(cd backend && .venv/bin/alembic upgrade head)
```

Run each command in a separate terminal from the repository root.

```bash
# API
(cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000)

# Review worker
(cd backend && .venv/bin/arq app.workers.settings.WorkerSettings)

# Dashboard
npm --prefix frontend run dev
```

Open the [dashboard](http://localhost:3000/dashboard), inspect the [API docs](http://localhost:8000/docs) or check [database and Redis connectivity](http://localhost:8000/api/v1/health).

## Testing and evaluation

The [CI workflow](.github/workflows/ci.yml) runs backend and frontend checks on pull requests and pushes to `main` and `develop`.

```bash
(cd backend && .venv/bin/ruff check app tests ../evaluation/scripts)
backend/.venv/bin/bandit -r backend/app -ll
(cd backend && .venv/bin/pytest tests)
backend/.venv/bin/python evaluation/scripts/run_eval.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test -- --run
npm --prefix frontend run build
```

The [evaluation harness](evaluation/scripts/run_eval.py) measures precision, recall, F1 and false positive rate against [labeled cases](evaluation/datasets/). The default baseline runs without live model calls. For a running API, use `backend/.venv/bin/python backend/scripts/smoke_test.py --base-url http://127.0.0.1:8000`.

## Production and operations

| Component | Deployment |
| --- | --- |
| Next.js frontend | Vercel proxies `/api/v1` to the backend via `API_ORIGIN`. |
| FastAPI and ARQ | Railway runs the API and review worker. |
| Persistent storage | Neon PostgreSQL stores repositories, reviews and findings. |
| Job queue | Upstash Redis connects the API to ARQ. |

Branch protection requires an up-to-date PR and passing `backend-checks` and `frontend-checks` before merge. Railway waits for CI and Vercel checks both jobs before promoting a production deployment.

A separate private GitHub Actions workflow checks Railway credit twice daily and sends GitHub mentions at US$2, US$1, US$0.50 and zero. Email delivery follows GitHub notification preferences. This monitor is independent of the review service and is not included in this repository.

[Deployment guide](docs/deployment.md) · [Production health](https://putri-pr-reviewer.vercel.app/api/v1/health) · [CI history](https://github.com/Putri-mahardika/Autonomous-PR-Reviewer-Architecture-Auditor/actions/workflows/ci.yml)
