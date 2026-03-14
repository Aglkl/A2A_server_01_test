import json

import httpx

from app.core.config import Settings
from app.mcp.notify_tools import HttpNotifyTools, build_notify_tools
from app.mcp.signing import NoopSigner


def test_build_notify_provider_defaults_to_mock_without_base_url() -> None:
    settings = Settings(
        notify_provider="auto",
        notify_api_base_url="",
    )
    provider = build_notify_tools(settings)
    assert provider.mode == "mock"


def test_http_notify_provider_calls_real_api_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/notify/send":
            payload = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "data": {
                        "channel": payload["channel"],
                        "title": payload["title"],
                        "content": payload["content"],
                        "receivers": payload["receivers"],
                        "status": "sent",
                    }
                },
            )
        return httpx.Response(404, json={"message": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://mock-notify.test", transport=transport)
    provider = HttpNotifyTools(
        base_url="https://mock-notify.test",
        api_token="demo-token",
        timeout=5,
        verify_ssl=True,
        endpoint_send="/notify/send",
        signer=NoopSigner(),
        client=client,
    )

    result = provider.send_notification(
        channel="email",
        title="daily_report",
        content="report_ready",
        receivers=["ops@example.com"],
    )

    assert result["channel"] == "email"
    assert result["status"] == "sent"


def test_http_notify_provider_routes_channel_path() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/notify/email":
            payload = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json={"data": {"channel": payload["channel"], "status": "sent"}})
        return httpx.Response(404, json={"message": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://mock-notify.test", transport=transport)
    provider = HttpNotifyTools(
        base_url="https://mock-notify.test",
        api_token="demo-token",
        timeout=5,
        verify_ssl=True,
        endpoint_send="/notify/send",
        signer=NoopSigner(),
        channel_paths={"email": "/notify/email"},
        client=client,
    )

    result = provider.send_notification(
        channel="email",
        title="daily_report",
        content="report_ready",
        receivers=["ops@example.com"],
    )

    assert result["channel"] == "email"
