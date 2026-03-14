from app.mcp.signing import HmacSha256Signer, HmacSha256TimestampSigner


def test_hmac_signer_generates_signature() -> None:
    signer = HmacSha256Signer(key_id="demo-key", secret="demo-secret")
    headers = signer.sign("GET", "/ads/snapshot", {"shop_id": "shop_001", "time_range": "7d"}, None)
    assert headers["X-Signature-Key"] == "demo-key"
    assert headers["X-Signature-Scheme"] == "hmac_sha256"
    assert len(headers["X-Signature"]) == 64


def test_hmac_timestamp_signer_generates_signature_and_headers() -> None:
    signer = HmacSha256TimestampSigner(key_id="demo-key", secret="demo-secret")
    headers = signer.sign("GET", "/shop/snapshot", {"shop_id": "shop_001"}, None)
    assert headers["X-Signature-Key"] == "demo-key"
    assert headers["X-Signature-Scheme"] == "hmac_sha256_ts"
    assert "X-Timestamp" in headers
    assert "X-Nonce" in headers
