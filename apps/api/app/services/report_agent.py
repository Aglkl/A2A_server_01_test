import json

from app.llm.client import LLMClient
from app.schemas.common import JsonDict
from app.schemas.tasks import TaskRecord


class ReportAgentService:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client

    def execute(self, task: TaskRecord, context: JsonDict) -> JsonDict:
        report_type = "经营分析报告"
        if "日报" in task.goal:
            report_type = "日报"
        elif "周报" in task.goal:
            report_type = "周报"
        elif "月报" in task.goal:
            report_type = "月报"

        sections = []
        for agent_name in ("data_agent", "product_ops_agent", "marketing_agent", "service_qc_agent", "content_agent"):
            artifact = context.get(agent_name)
            if artifact:
                sections.append({"section": agent_name, "summary": artifact.get("summary", "")})

        base_response = {
            "artifact_type": "report",
            "report_type": report_type,
            "summary": f"已完成 {report_type} 汇总，覆盖 {len(sections)} 个分析板块。",
            "executive_summary": "经营核心问题集中在低转化商品、售后热点与投放结构，建议按优先级推进商品优化、活动策略和客服话术整改。",
            "sections": sections,
            "recommended_actions": [
                "优先处理高退款与低转化商品",
                "对低 ROI 活动预算做结构调整",
                "把客服热点同步到内容与商品页优化流程",
            ],
        }

        if not self.llm_client:
            return base_response

        payload = {
            "report_type": report_type,
            "sections": sections,
            "goal": task.goal,
        }
        system_prompt = (
            "你是电商运营分析师，请根据输入输出报告核心摘要与行动建议。"
            "返回 JSON 对象，包含 executive_summary、recommended_actions。"
            "recommended_actions 为不超过 5 条的行动清单。"
        )
        user_prompt = f"输入数据: {json.dumps(payload, ensure_ascii=True)}"
        try:
            result = self.llm_client.chat_json(system_prompt, user_prompt)
        except Exception:
            return base_response

        if not isinstance(result.get("executive_summary"), str):
            return base_response

        return {
            "artifact_type": "report",
            "report_type": report_type,
            "summary": base_response["summary"],
            "executive_summary": result.get("executive_summary", base_response["executive_summary"]),
            "sections": sections,
            "recommended_actions": result.get("recommended_actions", base_response["recommended_actions"]),
        }
