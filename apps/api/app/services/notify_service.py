import httpx

from app.mcp.notify_tools import NotifyProvider
from app.notify.feishu import send_feishu_webhook
from app.schemas.common import JsonDict


class NotifyService:
    def __init__(
        self,
        notify_tools: NotifyProvider,
        default_channel: str = "console",
        fallback_channel: str | None = None,
        default_receivers: list[str] | None = None,
        feishu_webhook_url: str | None = None,
        feishu_webhook_secret: str | None = None,
        feishu_client: httpx.Client | None = None,
    ) -> None:
        self.notify_tools = notify_tools
        self.default_channel = default_channel or "console"
        self.fallback_channel = fallback_channel or ""
        self.default_receivers = default_receivers or []
        self.feishu_webhook_url = feishu_webhook_url or ""
        self.feishu_webhook_secret = feishu_webhook_secret or ""
        self.feishu_client = feishu_client

    def notify_task_result(
        self,
        title: str,
        content: str,
        receivers: list[str] | None = None,
        channel: str | None = None,
    ) -> JsonDict:
        target_channel = channel or self.default_channel
        target_receivers = receivers or self.default_receivers
        try:
            if target_channel == "feishu" and self.feishu_webhook_url:
                return send_feishu_webhook(
                    webhook_url=self.feishu_webhook_url,
                    title=title,
                    content=content,
                    secret=self.feishu_webhook_secret or None,
                    client=self.feishu_client,
                )
            return self.notify_tools.send_notification(
                channel=target_channel,
                title=title,
                content=content,
                receivers=target_receivers,
            )
        except Exception as exc:
            if self.fallback_channel and self.fallback_channel != target_channel:
                try:
                    if self.fallback_channel == "feishu" and self.feishu_webhook_url:
                        payload = send_feishu_webhook(
                            webhook_url=self.feishu_webhook_url,
                            title=title,
                            content=content,
                            secret=self.feishu_webhook_secret or None,
                            client=self.feishu_client,
                        )
                    else:
                        payload = self.notify_tools.send_notification(
                            channel=self.fallback_channel,
                            title=title,
                            content=content,
                            receivers=target_receivers,
                        )
                    payload["fallback_channel"] = self.fallback_channel
                    payload["primary_error"] = str(exc)
                    return payload
                except Exception as fallback_exc:
                    return {
                        "status": "failed",
                        "error": str(fallback_exc),
                        "primary_error": str(exc),
                    }
            return {"status": "failed", "error": str(exc)}
