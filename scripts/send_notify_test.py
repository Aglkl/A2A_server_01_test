import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
API_APP_DIR = os.path.join(PROJECT_ROOT, "apps", "api")
if API_APP_DIR not in sys.path:
    sys.path.append(API_APP_DIR)

from app.main import app


def main() -> None:
    service = app.state.notify_service
    result = service.notify_task_result(
        title="Operator_Hub 飞书通知测试",
        content="这是一条来自 Operator_Hub 的飞书通知测试消息。",
    )
    print(result)


if __name__ == "__main__":
    main()
