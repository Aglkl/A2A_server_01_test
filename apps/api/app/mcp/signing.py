from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any, Protocol


class RequestSigner(Protocol):
    scheme: str

    def sign(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None,
        body: str | None,
    ) -> dict[str, str]: ...


class NoopSigner:
    scheme = "none"

    def sign(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None,
        body: str | None,
    ) -> dict[str, str]:
        return {}


class HmacSha256Signer:
    scheme = "hmac_sha256"

    def __init__(self, key_id: str, secret: str) -> None:
        self.key_id = key_id
        self.secret = secret

    def sign(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None,
        body: str | None,
    ) -> dict[str, str]:
        canonical_params = ""
        if params:
            items = sorted((str(k), str(v)) for k, v in params.items())
            canonical_params = "&".join([f"{k}={v}" for k, v in items])
        payload = "\n".join([method.upper(), path, canonical_params, body or ""])
        digest = hmac.new(self.secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return {
            "X-Signature": digest,
            "X-Signature-Key": self.key_id,
            "X-Signature-Scheme": self.scheme,
        }


class HmacSha256TimestampSigner:
    scheme = "hmac_sha256_ts"

    def __init__(self, key_id: str, secret: str) -> None:
        self.key_id = key_id
        self.secret = secret

    def sign(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None,
        body: str | None,
    ) -> dict[str, str]:
        timestamp = str(int(time.time()))
        nonce = secrets.token_hex(8)
        canonical_params = ""
        if params:
            items = sorted((str(k), str(v)) for k, v in params.items())
            canonical_params = "&".join([f"{k}={v}" for k, v in items])
        payload = "\n".join([method.upper(), path, canonical_params, body or "", timestamp, nonce])
        digest = hmac.new(self.secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return {
            "X-Signature": digest,
            "X-Signature-Key": self.key_id,
            "X-Signature-Scheme": self.scheme,
            "X-Timestamp": timestamp,
            "X-Nonce": nonce,
        }


def build_signer(scheme: str, key_id: str | None, secret: str | None) -> RequestSigner:
    normalized = (scheme or "none").lower()
    if normalized in {"none", "noop"}:
        return NoopSigner()
    if normalized == "hmac_sha256":
        if not key_id or not secret:
            raise ValueError("HMAC 签名需要同时提供 key 和 secret")
        return HmacSha256Signer(key_id=key_id, secret=secret)
    if normalized == "hmac_sha256_ts":
        if not key_id or not secret:
            raise ValueError("HMAC 签名需要同时提供 key 和 secret")
        return HmacSha256TimestampSigner(key_id=key_id, secret=secret)
    raise ValueError(f"不支持的签名方案: {scheme}")
