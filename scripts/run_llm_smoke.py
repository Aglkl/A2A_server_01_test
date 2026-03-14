import os
import sys

from fastapi.testclient import TestClient

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
API_APP_DIR = os.path.join(PROJECT_ROOT, "apps", "api")
if API_APP_DIR not in sys.path:
    sys.path.append(API_APP_DIR)

from app.main import app


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    client = TestClient(app)
    create_resp = client.post(
        "/api/v1/tasks",
        json={
            "tenant_id": "shop_001",
            "title": "LLM smoke run",
            "goal": "Generate 7d performance report with optimization advice",
            "input_payload": {"shop_id": "shop_demo", "time_range": "7d"},
        },
    )
    print("create_status", create_resp.status_code)
    create_payload = create_resp.json()
    root_id = create_payload["root_task"]["task_id"]

    exec_resp = client.post(f"/api/v1/tasks/{root_id}/execute-plan")
    print("execute_status", exec_resp.status_code)
    exec_payload = exec_resp.json()
    print("root_status", exec_payload.get("status"))
    print("root_artifacts", [item.get("artifact_type") for item in exec_payload.get("artifacts", [])])

    children = client.get(f"/api/v1/tasks/{root_id}/children").json()
    for child in children:
        artifacts = child.get("artifacts") or []
        if not artifacts:
            continue
        artifact = artifacts[-1]
        print("\nagent", child["assigned_agent"])
        print("summary", artifact.get("summary"))
        artifact_type = artifact.get("artifact_type")
        if artifact_type == "product_diagnosis":
            print("diagnosis_sample", (artifact.get("diagnoses") or [])[:1])
        if artifact_type == "marketing_plan":
            print("strategy", artifact.get("strategy"))
            print("playbook_sample", (artifact.get("playbook") or [])[:2])
        if artifact_type == "service_qc_report":
            print("hotspots_sample", (artifact.get("hotspots") or [])[:3])
        if artifact_type == "content_bundle":
            print("content_sample", (artifact.get("content_blocks") or [])[:2])
        if artifact_type == "report":
            print("executive_summary", artifact.get("executive_summary"))
            print("recommended_actions_sample", (artifact.get("recommended_actions") or [])[:3])


if __name__ == "__main__":
    main()
