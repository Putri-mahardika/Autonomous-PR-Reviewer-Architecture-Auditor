# Production Deployment & Operations Guide (Phase 9)

This guide covers deploying **Autonomous PR Reviewer & Architecture Auditor** to production following Blueprint Section 3.5:

- **Frontend (Next.js)**: Vercel
- **Backend API (FastAPI) & ARQ Worker**: Railway or Render (using `backend/Dockerfile` and `render.yaml`)
- **PostgreSQL**: Railway Postgres or Supabase
- **Redis**: Railway Redis or Upstash

---

## 1. Environment & Secret Management

Never commit `.env` files. Set all secrets in your hosting platform's Secret Manager / Environment Variables:

### Backend API & Worker (`ENVIRONMENT=production`, `DEBUG=false`)
- `DATABASE_URL`: `postgresql+asyncpg://<user>:<password>@<host>:5432/<db>` (with SSL if required by provider)
- `REDIS_URL`: `rediss://:<password>@<host>:<port>/0`
- `SECRET_KEY`: 32+ char random secret (used to sign HTTP-only JWT session cookies)
- `TOKEN_ENCRYPTION_KEY`: valid Fernet base64 key (used to encrypt GitHub tokens at rest)
- `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`
- `GITHUB_OAUTH_REDIRECT_URI`: `https://api.<your-domain>/api/v1/auth/github/callback`
- `GITHUB_WEBHOOK_SECRET`: strong random secret matching your GitHub webhook/App configuration
- `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`
- `FRONTEND_URL`: `https://<your-frontend-domain>`
- `CORS_ORIGINS`: `["https://<your-frontend-domain>"]`

### Frontend (Vercel)
- `NEXT_PUBLIC_API_URL`: `https://api.<your-domain>/api/v1`

---

## 2. Production GitHub OAuth / GitHub App Setup

1. Update your GitHub OAuth App (or GitHub App) **Authorization callback URL** to:
   `https://api.<your-domain>/api/v1/auth/github/callback`
2. Configure the repository or GitHub App **Webhook URL** to:
   `https://api.<your-domain>/api/v1/webhooks/github`
3. Ensure SSL verification is enabled (HTTPS only) and `Pull requests` events are subscribed.

---

## 3. Monitoring, Logging & Health Checks

- **Readiness Endpoint**: Configure your platform health check on `GET /api/v1/health`.
  - Returns `200 OK` when both PostgreSQL and Redis are reachable.
  - Returns `503 Service Unavailable` (`degraded`) if either dependency is down.
- **Structured Logs**: FastAPI and ARQ worker emit stdout logs without printing secrets or HTTP Authorization headers (`httpx` / `sqlalchemy.engine` set to `WARNING`).
- **Smoke Test** after every deploy:
  ```bash
  python backend/scripts/smoke_test.py --base-url https://api.<your-domain>
  ```

---

## 4. Database Backup & Recovery

### Automated Daily Backup (PostgreSQL)
Schedule daily `pg_dump` backups via managed Postgres (Railway/Supabase) or cron:
```bash
pg_dump "$DATABASE_URL" --format=custom --no-owner --file="backup_$(date +%Y%m%d_%H%M%S).dump"
```

### Restore Verification
Test recovery on a staging/test database before relying on backups:
```bash
pg_restore --clean --if-exists --no-owner --dbname="$RESTORE_DATABASE_URL" backup_file.dump
```
