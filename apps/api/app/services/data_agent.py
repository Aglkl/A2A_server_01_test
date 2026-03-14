from app.mcp.ads_tools import AdsPlatformProvider
from app.mcp.customer_service_tools import CustomerServiceProvider
from app.mcp.ecommerce_tools import EcommercePlatformProvider
from app.schemas.common import JsonDict
from app.schemas.tasks import TaskRecord


class DataAgentService:
    def __init__(
        self,
        ecommerce_tools: EcommercePlatformProvider,
        ads_tools: AdsPlatformProvider,
        customer_service_tools: CustomerServiceProvider,
    ) -> None:
        self.ecommerce_tools = ecommerce_tools
        self.ads_tools = ads_tools
        self.customer_service_tools = customer_service_tools

    def execute(self, task: TaskRecord) -> JsonDict:
        shop_id = str(task.input_payload.get("shop_id", "demo_shop"))
        time_range = str(task.input_payload.get("time_range", "7d"))
        snapshot = self.ecommerce_tools.query_shop_snapshot(shop_id=shop_id, time_range=time_range)
        product_metrics = self.ecommerce_tools.query_product_metrics(shop_id=shop_id, time_range=time_range)
        ads_snapshot = self.ads_tools.query_ads_snapshot(shop_id=shop_id, time_range=time_range)
        campaigns = self.ads_tools.query_campaign_performance(shop_id=shop_id, time_range=time_range)
        sessions = self.customer_service_tools.query_sessions(shop_id=shop_id, time_range=time_range, limit=5)
        after_sales = self.customer_service_tools.query_after_sales(shop_id=shop_id, time_range=time_range)
        negative_reviews = [
            review for review in self.ecommerce_tools.query_reviews(shop_id=shop_id, limit=5) if review["sentiment"] == "negative"
        ]
        low_conversion_products = [
            {
                "product_id": item["product_id"],
                "product_name": item["product_name"],
                "conversion_rate": item["conversion_rate"],
                "refund_rate": item["refund_rate"],
            }
            for item in product_metrics
            if item["conversion_rate"] < 0.02 or item["refund_rate"] > 0.05
        ]
        return {
            "artifact_type": "shop_snapshot",
            "summary": f"已完成店铺 {shop_id} 在 {time_range} 范围内的经营数据采集，共识别 {len(low_conversion_products)} 个重点商品和 {len(negative_reviews)} 条负向评价样本。",
            "shop_snapshot": snapshot,
            "product_metrics": product_metrics,
            "ads_snapshot": ads_snapshot,
            "campaigns": campaigns,
            "customer_sessions": sessions,
            "after_sales_tickets": after_sales,
            "negative_reviews": negative_reviews,
            "focus_products": low_conversion_products,
        }
