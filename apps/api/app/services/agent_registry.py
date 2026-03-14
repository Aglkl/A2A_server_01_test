from app.schemas.agents import AgentCard


class AgentRegistryService:
    def __init__(self) -> None:
        self._cards = {
            "orchestrator_agent": AgentCard(
                agent_name="orchestrator_agent",
                display_name="Orchestrator Agent",
                role="编排调度",
                supports_local_execution=False,
                supported_task_kinds=["root"],
                description="负责根任务拆解、子任务路由和执行计划编排。",
            ),
            "data_agent": AgentCard(
                agent_name="data_agent",
                display_name="Data Agent",
                role="数据采集与口径统一",
                supports_local_execution=True,
                supported_task_kinds=["child"],
                description="通过 MCP 工具拉取店铺、商品、评价和经营指标数据。",
            ),
            "product_ops_agent": AgentCard(
                agent_name="product_ops_agent",
                display_name="商品运营 Agent",
                role="商品诊断",
                supports_local_execution=True,
                supported_task_kinds=["child"],
                description="负责识别低点击、低转化、滞销和高退款商品。",
            ),
            "marketing_agent": AgentCard(
                agent_name="marketing_agent",
                display_name="营销活动 Agent",
                role="活动策划",
                supports_local_execution=True,
                supported_task_kinds=["child"],
                description="负责活动节奏、促销机制和资源位策略设计。",
            ),
            "service_qc_agent": AgentCard(
                agent_name="service_qc_agent",
                display_name="客服质检 Agent",
                role="客服与售后分析",
                supports_local_execution=True,
                supported_task_kinds=["child"],
                description="负责会话质检、售后热点和差评风险识别。",
            ),
            "content_agent": AgentCard(
                agent_name="content_agent",
                display_name="内容生成 Agent",
                role="文案生成",
                supports_local_execution=True,
                supported_task_kinds=["child"],
                description="负责活动文案、商品卖点和客服回复草稿生成。",
            ),
            "report_agent": AgentCard(
                agent_name="report_agent",
                display_name="报表分析 Agent",
                role="报告汇总",
                supports_local_execution=True,
                supported_task_kinds=["child"],
                description="负责汇总诊断结果并产出经营分析报告。",
            ),
        }

    def list_agents(self) -> list[AgentCard]:
        return list(self._cards.values())

    def get_agent(self, agent_name: str) -> AgentCard | None:
        return self._cards.get(agent_name)
