import argparse
import sys

import httpx


def run_smoke_test(base_url: str) -> int:
    """Menjalankan smoke test dasar terhadap deployment backend API (Phase 9)."""
    api_base = base_url.rstrip("/")
    print(f"Running smoke tests against {api_base} ...")

    with httpx.Client(timeout=15.0) as client:
        # 1. Health & Readiness check (DB + Redis)
        health_res = client.get(f"{api_base}/api/v1/health")
        if health_res.status_code != 200:
            print(f"[FAIL] GET /api/v1/health -> HTTP {health_res.status_code}: {health_res.text}")
            return 1
        health_data = health_res.json()
        if health_data.get("database") != "ok" or health_data.get("redis") != "ok":
            print(f"[FAIL] Health degraded: {health_data}")
            return 1
        print(f"[PASS] GET /api/v1/health -> {health_data}")

        # 2. Swagger / OpenAPI availability
        openapi_res = client.get(f"{api_base}/openapi.json")
        if openapi_res.status_code != 200:
            print(f"[FAIL] GET /openapi.json -> HTTP {openapi_res.status_code}")
            return 1
        print("[PASS] GET /openapi.json -> 200 OK")

        # 3. Private endpoint authentication guard
        me_res = client.get(f"{api_base}/api/v1/auth/me")
        if me_res.status_code != 401:
            print(f"[FAIL] GET /api/v1/auth/me expected 401, got {me_res.status_code}")
            return 1
        print("[PASS] GET /api/v1/auth/me -> 401 Unauthorized (auth guard active)")

        # 4. Webhook signature rejection check
        wh_res = client.post(
            f"{api_base}/api/v1/webhooks/github",
            json={"action": "opened"},
            headers={
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "smoke-test-001",
                "X-Hub-Signature-256": "sha256=invalid",
            },
        )
        if wh_res.status_code != 401:
            print(f"[FAIL] POST /api/v1/webhooks/github expected 401, got {wh_res.status_code}")
            return 1
        print("[PASS] POST /api/v1/webhooks/github -> 401 (HMAC verification active)")

    print("\nAll production smoke tests PASSED.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run production smoke tests")
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Deployed backend base URL (e.g. https://api.example.com)",
    )
    args = parser.parse_args()
    sys.exit(run_smoke_test(args.base_url))
