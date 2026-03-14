import json

from app.llm.client import LLMClient
from app.schemas.common import JsonDict
from app.schemas.tasks import TaskRecord


class ServiceQCAgentService:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client

    def execute(self, task: TaskRecord, context: JsonDict) -> JsonDict:
        data = context.get("data_agent", {})
        sessions = data.get("customer_sessions", [])
        after_sales = data.get("after_sales_tickets", [])
        negative_reviews = data.get("negative_reviews", [])
        hotspots = sorted(
            {
                item.get("topic") or item.get("reason")
                for item in sessions + after_sales + negative_reviews
                if item.get("topic") or item.get("reason")
            }
        )
        base_response = {
            "artifact_type": "service_qc_report",
            "summary": f"已完成客服质检，共识别 {len(hotspots)} 个高频问题热点。",
            "hotspots": hotspots,
            "recommendations": [
                "针对物流慢与包装破损建立标准补偿话术",
                "对气味、质量类问题追加商品说明与客服解释模板",
                "售后工单 24 小时内闭环并同步异常商品池",
            ],
        }

        if not self.llm_client:
            return base_response

        payload = {
            "sessions": sessions,
            "after_sales": after_sales,
            "negative_reviews": negative_reviews,
        }
        system_prompt = (
            "你是电商客服质检专家，请根据输入输出质检结论。"
            "返回 JSON 对象，包含 summary、hotspots、recommendations。"
            "hotspots 为问题关键词数组，recommendations 为不超过 5 条的可执行建议。"
        )
        user_prompt = f"输入数据: {json.dumps(payload, ensure_ascii=True)}"
        try:
            result = self.llm_client.chat_json(system_prompt, user_prompt)
        except Exception:
            return base_response

        if not isinstance(result.get("summary"), str) or not isinstance(result.get("hotspots"), list):
            return base_response

        return {
            "artifact_type": "service_qc_report",
            "summary": result.get("summary", base_response["summary"]),
            "hotspots": result.get("hotspots", base_response["hotspots"]),
            "recommendations": result.get("recommendations", base_response["recommendations"]),
        }
