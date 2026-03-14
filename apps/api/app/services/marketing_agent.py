import json

from app.llm.client import LLMClient
from app.mcp.knowledge_tools import KnowledgeBaseProvider
from app.schemas.common import JsonDict
from app.schemas.tasks import TaskRecord


class MarketingAgentService:
    def __init__(self, knowledge_tools: KnowledgeBaseProvider, llm_client: LLMClient | None = None) -> None:
        self.knowledge_tools = knowledge_tools
        self.llm_client = llm_client

    def execute(self, task: TaskRecord, context: JsonDict) -> JsonDict:
        data = context.get("data_agent", {})
        ads_snapshot = data.get("ads_snapshot", {})
        campaigns = data.get("campaigns", [])
        references = self.knowledge_tools.search_documents(query=task.goal, limit=2)
        roi = ads_snapshot.get("roi", 0)
        strategy = "优先加码高 ROI 老客复购计划" if roi >= 2.5 else "先收缩低 ROI 拉新投放，改做高意向人群再营销"
        base_response = {
            "artifact_type": "marketing_plan",
            "summary": "已生成活动策划与投放策略建议。",
            "strategy": strategy,
            "campaign_recommendations": campaigns[:2],
            "playbook": [
                "活动预热期提前 7 天种草和私域触达",
                "主推高转化与高好评商品，降低低效流量消耗",
                "活动日实时盯 ROI、转化率和退款预警",
            ],
            "references": references,
        }

        if not self.llm_client:
            return base_response

        payload = {
            "goal": task.goal,
            "ads_snapshot": ads_snapshot,
            "campaigns": campaigns,
            "references": references,
        }
        system_prompt = (
            "你是电商营销策划专家，需要输出可执行的投放策略与活动方案。"
            "请返回 JSON 对象，包含 summary、strategy、campaign_recommendations、playbook。"
            "campaign_recommendations 为数组，playbook 为不超过 5 条的策略清单。"
        )
        user_prompt = f"输入数据: {json.dumps(payload, ensure_ascii=True)}"
        try:
            result = self.llm_client.chat_json(system_prompt, user_prompt)
        except Exception:
            return base_response

        if not isinstance(result.get("summary"), str) or not isinstance(result.get("playbook"), list):
            return base_response

        return {
            "artifact_type": "marketing_plan",
            "summary": result.get("summary", base_response["summary"]),
            "strategy": result.get("strategy", base_response["strategy"]),
            "campaign_recommendations": result.get("campaign_recommendations", base_response["campaign_recommendations"]),
            "playbook": result.get("playbook", base_response["playbook"]),
            "references": references,
        }
