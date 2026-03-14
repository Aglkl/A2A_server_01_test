import time

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_enqueue_and_dispatch_queue_plan() -> None:
    created = client.post(
        "/api/v1/tasks",
        json={
            "tenant_id": "shop_001",
            "title": "经营诊断",
            "goal": "生成近7天经营分析报告",
            "input_payload": {"shop_id": "shop_demo", "time_range": "7d"},
        },
    ).json()
    root_task_id = created["root_task"]["task_id"]

    enqueue = client.post(f"/api/v1/tasks/{root_task_id}/enqueue")
    assert enqueue.status_code == 200
    enqueue_payload = enqueue.json()
    assert enqueue_payload["pending_count"] >= 1

    for _ in range(6):
        dispatch = client.post("/api/v1/execution/dispatch", params={"max_tasks": 2, "concurrency": 1})
        assert dispatch.status_code == 200
        task = client.get(f"/api/v1/tasks/{root_task_id}")
        assert task.status_code == 200
        if task.json()["status"] in {"completed", "failed"}:
            break
        time.sleep(0.2)

    final_task = client.get(f"/api/v1/tasks/{root_task_id}")
    assert final_task.status_code == 200
    assert final_task.json()["status"] == "completed"
