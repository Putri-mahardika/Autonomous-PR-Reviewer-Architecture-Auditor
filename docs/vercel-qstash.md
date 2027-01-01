# Deploy the review API with QStash

Use a separate Vercel FastAPI project rooted at backend. Keep the existing Railway service on ARQ during the transition. Both services must use the same migrated PostgreSQL database, encryption keys and GitHub App. Run Alembic migrations once before deployment. Do not run migrations on every function invocation.

1. Set the production variables listed in backend/.env.example. Keep secrets in production only. Set QUEUE_BACKEND=qstash and configure QSTASH_URL, QSTASH_TOKEN and both signing keys from the Upstash integration.
2. Set QSTASH_CALLBACK_URL to the stable HTTPS production API domain followed by /api/v1/jobs/review. The URL must match the signed destination exactly. Use the frontend domain for OAuth callbacks and cookie-based requests.
3. Confirm /api/v1/health reports database and Redis connectivity and queue configuration. This check does not validate delivery. Unsigned POSTs to the job endpoint must fail.
4. Test a signed delivery on an isolated PR and verify a completed database review and matching GitHub review. Switch the frontend API_ORIGIN and GitHub App webhook only after testing. Verify login, manual review, push, close and reopen. Keep a single webhook destination.
5. For rollback, switch the webhook and frontend origin back to Railway and redeploy the frontend. Keep the Vercel callback reachable for messages already in flight. Check outstanding jobs before retiring either service.

QStash sends only the review UUID. The callback verifies the signature, destination and request body, then claims the queued review under a row lock. Delivery failures before the claim can be retried. After the claim, avoid replaying potentially published comments. Check GitHub before manually retrying failed or stalled jobs. The worker uses a 260-second budget within a 300-second function. Large PRs may need a longer-running worker.
