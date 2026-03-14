from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_create_task_generates_children() -> None:
    response = client.post(
        "/api/v1/tasks",
        json={
            "tenant_id": "shop_001",
            "title": "商品转化诊断",
            "goal": "分析近7天商品转化下降原因并输出优化建议",
            "input_payload": {"shop_id": "s001", "time_range": "7d"},
            "approval_required": True,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["root_task"]["task_kind"] == "root"
    assert len(payload["child_tasks"]) == 4
    root_task_id = payload["root_task"]["task_id"]

    children = client.get(f"/api/v1/tasks/{root_task_id}/children")
    assert children.status_code == 200
    assert len(children.json()) == 4


def test_illegal_transition_is_blocked() -> None:
    created = client.post(
        "/api/v1/tasks",
        json={
            "tenant_id": "shop_001",
            "title": "活动策略",
            "goal": "生成双11活动策略",
        },
    ).json()
    task_id = created["root_task"]["task_id"]
    response = client.post(
        f"/api/v1/tasks/{task_id}/status",
        json={"to_status": "completed", "actor": "tester"},
    )
    assert response.status_code == 400


def test_approval_flow_moves_task_status() -> None:
    created = client.post(
        "/api/v1/tasks",
        json={
            "tenant_id": "shop_001",
            "title": "客服风险复盘",
            "goal": "分析客服差评与售后风险",
        },
    ).json()
    task_id = created["root_task"]["task_id"]

    client.post(
        f"/api/v1/tasks/{task_id}/status",
        json={"to_status": "accepted", "actor": "tester"},
    )
    client.post(
        f"/api/v1/tasks/{task_id}/status",
        json={"to_status": "running", "actor": "tester"},
    )

    approval = client.post(
        "/api/v1/approvals",
        json={
            "task_id": task_id,
            "tenant_id": "shop_001",
            "reason": "需要人工确认是否批量回复",
            "requested_by": "ops_lead",
        },
    )
    assert approval.status_code == 200
    approval_id = approval.json()["approval_id"]

    decision = client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        json={"decided_by": "manager", "approved": True, "comment": "同意执行"},
    )
    assert decision.status_code == 200

    task = client.get(f"/api/v1/tasks/{task_id}")
    assert task.status_code == 200
    assert task.json()["status"] == "approved"

    events = client.get(f"/api/v1/tasks/{task_id}/events")
    assert events.status_code == 200
    event_types = [item["event_type"] for item in events.json()]
    assert "task.waiting_approval" in event_types
    assert "task.approved" in event_types

    actions = client.get(f"/api/v1/approvals/{approval_id}/actions")
    assert actions.status_code == 200
    action_types = [item["action_type"] for item in actions.json()]
    assert "requested" in action_types
    assert "approved" in action_types


def test_execute_data_agent_child_task() -> None:
    created = client.post(
        "/api/v1/tasks",
        json={
            "tenant_id": "shop_001",
            "title": "经营数据采集",
            "goal": "分析近7天商品转化下降原因并输出优化建议",
            "input_payload": {"shop_id": "shop_demo", "time_range": "7d"},
        },
    ).json()
    child_task = created["child_tasks"][0]
    response = client.post(f"/api/v1/tasks/{child_task['task_id']}/execute")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["artifacts"][0]["artifact_type"] == "shop_snapshot"
    assert payload["artifacts"][0]["shop_snapshot"]["shop_id"] == "shop_demo"


def test_list_agents_contains_data_agent() -> None:
    response = client.get("/api/v1/agents")
    assert response.status_code == 200
    names = [item["agent_name"] for item in response.json()]
    assert "data_agent" in names


def test_execute_plan_generates_report() -> None:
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
    response = client.post(f"/api/v1/tasks/{root_task_id}/execute-plan")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    artifact_types = [item.get("artifact_type") for item in payload.get("artifacts", [])]
    assert "report" in artifact_types

    report = client.get(f"/api/v1/tasks/{root_task_id}/report")
    assert report.status_code == 200
    report_payload = report.json()
    assert report_payload["report"]["report_type"] in {"日报", "周报", "月报", "经营分析报告"}
