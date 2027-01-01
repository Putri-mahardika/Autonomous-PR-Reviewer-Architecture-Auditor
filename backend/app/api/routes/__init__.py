from fastapi import APIRouter

from app.api.routes import (
    auth,
    findings,
    github,
    health,
    pull_requests,
    repositories,
    reviews,
    webhook,
)
from app.workers import qstash_jobs

# Gabungkan seluruh router modul API v1 sesuai struktur Blueprint Section 5.5
api_router = APIRouter()
api_router.include_router(qstash_jobs.router)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(github.router)
api_router.include_router(webhook.router)
api_router.include_router(repositories.router)
api_router.include_router(pull_requests.router)
api_router.include_router(reviews.router)
api_router.include_router(findings.router)
