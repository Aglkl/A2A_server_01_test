from app.schemas.tasks import TaskPlanStep


class OrchestratorService:
    def build_plan(self, goal: str) -> list[TaskPlanStep]:
        if "活动" in goal:
            return [
                TaskPlanStep(title="拉取活动与经营数据", assigned_agent="data_agent"),
                TaskPlanStep(title="生成活动策略建议", assigned_agent="marketing_agent", depends_on_step=1),
                TaskPlanStep(title="生成活动文案草稿", assigned_agent="content_agent", depends_on_step=2),
                TaskPlanStep(title="汇总活动复盘报告", assigned_agent="report_agent", depends_on_step=3),
            ]
        if "客服" in goal or "差评" in goal or "售后" in goal:
            return [
                TaskPlanStep(title="拉取客服与评价数据", assigned_agent="data_agent"),
                TaskPlanStep(title="分析客服质检问题", assigned_agent="service_qc_agent", depends_on_step=1),
                TaskPlanStep(title="生成客服改进建议", assigned_agent="content_agent", depends_on_step=2),
                TaskPlanStep(title="输出客服质检报告", assigned_agent="report_agent", depends_on_step=3),
            ]
        return [
            TaskPlanStep(title="拉取商品与经营数据", assigned_agent="data_agent"),
            TaskPlanStep(title="分析商品运营问题", assigned_agent="product_ops_agent", depends_on_step=1),
            TaskPlanStep(title="生成优化建议文案", assigned_agent="content_agent", depends_on_step=2),
            TaskPlanStep(title="汇总经营分析报告", assigned_agent="report_agent", depends_on_step=3),
        ]