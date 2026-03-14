import httpx

from app.notify.feishu import build_feishu_payload, generate_feishu_sign, send_feishu_webhook


def test_generate_feishu_sign_is_deterministic() -> None:
    sign = generate_feishu_sign("demo-secret", 1700000000)
    assert isinstance(sign, str)
    assert len(sign) > 10


def test_build_feishu_payload_without_secret() -> None:
    payload = build_feishu_payload("title", "content", secret=None, timestamp=1700000000)
    assert payload["msg_type"] == "text"
    assert payload["content"]["text"] == "title\ncontent"
    assert "timestamp" not in payload
    assert "sign" not in payload


def test_build_feishu_payload_with_secret() -> None:
    payload = build_feishu_payload("title", "content", secret="demo-secret", timestamp=1700000000)
    assert payload["msg_type"] == "text"
    assert payload["content"]["text"] == "title\ncontent"
    assert payload["timestamp"] == "1700000000"
    assert payload["sign"]


def test_send_feishu_webhook() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/hook/abc" and request.method == "POST":
            return httpx.Response(200, json={"code": 0, "msg": "success"})
        return httpx.Response(404, json={"code": 1, "msg": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://mock-feishu.test", transport=transport)
    result = send_feishu_webhook(
        webhook_url="https://mock-feishu.test/hook/abc",
        title="title",
        content="content",
        secret=None,
        client=client,
        timestamp=1700000000,
    )
    assert result["code"] == 0
