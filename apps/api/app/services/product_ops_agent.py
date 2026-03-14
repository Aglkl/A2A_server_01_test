import json

from app.llm.client import LLMClient
from app.schemas.common import JsonDict
from app.schemas.tasks import TaskRecord


class ProductOpsAgentService:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client

    def execute(self, task: TaskRecord, context: JsonDict) -> JsonDict:
        data = context.get("data_agent", {})
        focus_products = data.get("focus_products", [])
        diagnoses = []
        for item in focus_products:
            diagnoses.append(
                {
                    "product_id": item["product_id"],
                    "product_name": item["product_name"],
                    "problem": "转化偏低或退款偏高",
                    "suggestion": f"优先优化 {item['product_name']} 的标题卖点、主图场景与评价解释区，降低退款顾虑。",
                }
            )
        base_response = {
            "artifact_type": "product_diagnosis",
            "summary": f"完成商品运营诊断，共输出 {len(diagnoses)} 条重点商品优化建议。",
            "diagnoses": diagnoses,
            "action_items": [
                "重写核心商品标题与主图文案",
                "补充高频差评解释与售后承诺",
                "对高退款商品单独做详情页澄清",
            ],
        }

        if not self.llm_client:
            return base_response

        payload = {
            "focus_products": focus_products,
            "negative_reviews": data.get("negative_reviews", []),
            "shop_snapshot": data.get("shop_snapshot", {}),
        }
        system_prompt = (
            "你是电商商品运营专家，需要基于输入数据输出可执行的商品诊断建议。"
            "请返回 JSON 对象，包含 summary、diagnoses、action_items。"
            "diagnoses 为数组，每项包含 product_id、product_name、problem、suggestion。"
            "action_items 为不超过 5 条的可执行动作列表。"
        )
        user_prompt = f"输入数据: {json.dumps(payload, ensure_ascii=True)}"
        try:
            result = self.llm_client.chat_json(system_prompt, user_prompt)
        except Exception:
            return base_response

        diagnoses = result.get("diagnoses")
        action_items = result.get("action_items")
        summary = result.get("summary")
        if not isinstance(diagnoses, list) or not isinstance(action_items, list) or not isinstance(summary, str):
            return base_response

        return {
            "artifact_type": "product_diagnosis",
            "summary": summary,
            "diagnoses": diagnoses,
            "action_items": action_items,
        }
