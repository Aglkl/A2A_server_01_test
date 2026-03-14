import httpx

from app.core.audit import AuditLogger


def test_audit_logger_writes_file(tmp_path) -> None:
    log_path = tmp_path / "audit.log"
    logger = AuditLogger(enabled=True, path=str(log_path))
    logger.log_event("test_event", {"foo": "bar"})
    content = log_path.read_text(encoding="utf-8")
    assert "test_event" in content
    assert "foo" in content


def test_audit_logger_webhook(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/audit" and request.method == "POST":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://audit.test", transport=transport)
    logger = AuditLogger(
        enabled=True,
        path=str(tmp_path / "audit.log"),
        webhook_url="https://audit.test/audit",
        client=client,
    )
    logger.log_event("audit_event", {"tenant_id": "t1"})
