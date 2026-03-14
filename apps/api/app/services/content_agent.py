import json

from app.llm.client import LLMClient
from app.schemas.common import JsonDict
from app.schemas.tasks import TaskRecord


class ContentAgentService:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client

    def execute(self, task: TaskRecord, context: JsonDict) -> JsonDict:
        product_artifact = context.get("product_ops_agent", {})
        marketing_artifact = context.get("marketing_agent", {})
        service_artifact = context.get("service_qc_agent", {})

        content_blocks = []
        if product_artifact:
            content_blocks.append("商品卖点文案：净味去污更安心，家庭场景一洗即净。")
        if marketing_artifact:
            content_blocks.append("活动页文案：限时加购立减，老客复购专享福利同步开启。")
        if service_artifact:
            content_blocks.append("客服回复草稿：很抱歉影响您的体验，我们已优先安排补发/补偿。")
        if not content_blocks:
            content_blocks.append("运营内容草稿：围绕核心卖点、活动利益点和服务承诺展开。")

        base_response = {
            "artifact_type": "content_bundle",
            "summary": f"已生成 {len(content_blocks)} 组内容草稿。",
            "content_blocks": content_blocks,
        }

        if not self.llm_client:
            return base_response

        payload = {
            "product_diagnosis": product_artifact,
            "marketing_plan": marketing_artifact,
            "service_qc": service_artifact,
        }
        system_prompt = (
            "你是电商内容运营专家，请基于输入生成运营内容草稿。"
            "返回 JSON 对象，包含 summary、content_blocks。"
            "content_blocks 为数组，每条为一段可直接使用的内容。"
        )
        user_prompt = f"输入数据: {json.dumps(payload, ensure_ascii=True)}"
        try:
            result = self.llm_client.chat_json(system_prompt, user_prompt)
        except Exception:
            return base_response

        if not isinstance(result.get("content_blocks"), list):
            return base_response

        return {
            "artifact_type": "content_bundle",
            "summary": result.get("summary", base_response["summary"]),
            "content_blocks": result.get("content_blocks", base_response["content_blocks"]),
        }
