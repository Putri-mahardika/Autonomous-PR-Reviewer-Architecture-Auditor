from types import SimpleNamespace

from app.api.routes import health


async def test_ops_requires_secret(monkeypatch):
    request = SimpleNamespace(headers={"authorization": "Bearer wrong"})
    for secret in ("", "test-secret"):
        monkeypatch.setattr(
            health, "get_settings", lambda secret=secret: SimpleNamespace(OPS_MONITOR_TOKEN=secret)
        )
        assert (await health.check_services(request)).status_code == 401
