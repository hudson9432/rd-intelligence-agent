"""Working through a stored plan over HTTP, including what is refused."""

import csv
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import ActionPlan, TaskCompletion

GOAL = "Decide whether retrieval augmented generation is reliable for our product."


@pytest.fixture
def mission_id(client: TestClient) -> str:
    created = client.post("/missions", json={"title": "RAG", "goal": GOAL}).json()
    assert client.post(f"/missions/{created['id']}/run").json()["status"] == "completed"
    return created["id"]


def board(client: TestClient, mission_id: str) -> dict:
    response = client.get(f"/missions/{mission_id}/tasks")
    assert response.status_code == 200
    return response.json()


def update(client: TestClient, mission_id: str, task_id: str, completed: bool):
    return client.patch(
        f"/missions/{mission_id}/tasks/{task_id}", json={"completed": completed}
    )


def test_a_new_plan_starts_at_zero_with_its_evidence_attached(
    client: TestClient, mission_id: str
) -> None:
    result = board(client, mission_id)
    first, second = result["tasks"]

    assert result["progress_percent"] == 0
    assert first["state"] == "ready"
    assert second["state"] == "locked"
    assert [item["id"] for item in second["blocked_by"]] == [first["id"]]
    stored = client.get(f"/missions/{mission_id}/workspace").json()["evidence"]
    stored_ids = {item["id"] for item in stored}
    for task in result["tasks"]:
        assert task["addresses_text"]
        assert task["evidence_ids"]
        assert set(task["evidence_ids"]) <= stored_ids
    assert (first["addresses_kind"], first["evidence_scope"]) == ("claim", "claim")
    assert (second["addresses_kind"], second["evidence_scope"]) == (
        "question",
        "direction",
    )


def test_a_locked_task_is_refused_and_nothing_is_saved(
    client: TestClient, session: Session, mission_id: str
) -> None:
    first, second = board(client, mission_id)["tasks"]

    response = update(client, mission_id, second["id"], True)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "task_locked"
    assert response.json()["detail"]["task_ids"] == [first["id"]]
    assert session.scalars(select(TaskCompletion)).all() == []


def test_progress_is_stored_and_reaches_100(
    client: TestClient, mission_id: str
) -> None:
    first, second = board(client, mission_id)["tasks"]

    halfway = update(client, mission_id, first["id"], True).json()
    assert halfway["progress_percent"] == 50
    assert [task["state"] for task in halfway["tasks"]] == ["done", "ready"]
    assert halfway["tasks"][0]["completed_at"]

    assert update(client, mission_id, second["id"], True).status_code == 200
    # Read back through a separate request, not from the update's own answer.
    final = board(client, mission_id)
    assert final["progress_percent"] == 100
    assert final["remaining_hours"] == 0


def test_a_prerequisite_cannot_be_reopened_under_finished_work(
    client: TestClient, mission_id: str
) -> None:
    first, second = board(client, mission_id)["tasks"]
    update(client, mission_id, first["id"], True)
    update(client, mission_id, second["id"], True)

    refused = update(client, mission_id, first["id"], False)
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "dependent_tasks_completed"

    assert update(client, mission_id, second["id"], False).status_code == 200
    assert update(client, mission_id, first["id"], False).json()["done_count"] == 0


def test_each_real_change_is_recorded_once(client: TestClient, mission_id: str) -> None:
    first = board(client, mission_id)["tasks"][0]
    update(client, mission_id, first["id"], True)
    update(client, mission_id, first["id"], True)
    update(client, mission_id, first["id"], False)

    events = client.get(f"/missions/{mission_id}/events").json()

    changes = [item for item in events if item["agent_name"] == "user"]
    assert [item["event_type"] for item in changes] == [
        "task_completed",
        "task_reopened",
    ]
    assert changes[0]["metadata"]["progress_percent"] == 50
    # Tracking work must not disturb the finished run it belongs to.
    assert client.get(f"/missions/{mission_id}/workspace").json()["action_plan"]


def test_progress_resets_only_when_the_planned_work_changes(
    session: Session, client: TestClient, mission_id: str
) -> None:
    from app.repositories.action_plan import ActionPlanRepository
    from app.schemas.action_plan import ActionPlanCreate

    first = board(client, mission_id)["tasks"][0]
    update(client, mission_id, first["id"], True)
    repository = ActionPlanRepository(session)
    stored = repository.get_for_mission(mission_id)
    same = ActionPlanCreate.model_validate(stored, from_attributes=True)

    repository.save(same)
    assert board(client, mission_id)["done_count"] == 1

    changed = same.model_copy(update={"tasks_json": same.tasks_json[:1]})
    changed.tasks_json[0].title = "A different experiment"
    repository.save(changed)
    assert board(client, mission_id)["done_count"] == 0


def test_a_stored_plan_with_broken_dependencies_is_reported(
    session: Session, client: TestClient, mission_id: str
) -> None:
    plan = session.scalars(select(ActionPlan)).one()
    task = dict(plan.tasks_json[0])
    plan.tasks_json = [{**task, "dependencies": [task["id"]]}]
    session.commit()

    response = client.get(f"/missions/{mission_id}/tasks")

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "invalid_task_graph"


def test_deleting_a_mission_removes_its_progress(
    session: Session, client: TestClient, mission_id: str
) -> None:
    first = board(client, mission_id)["tasks"][0]
    update(client, mission_id, first["id"], True)

    session.execute(
        text("DELETE FROM research_missions WHERE id = :id"), {"id": mission_id}
    )
    session.commit()

    assert session.scalars(select(TaskCompletion)).all() == []


def test_missing_missions_plans_and_tasks_are_distinguished(
    client: TestClient, mission_id: str
) -> None:
    unknown = "00000000-0000-0000-0000-000000000000"
    unrun = client.post("/missions", json={"title": "New", "goal": GOAL}).json()["id"]

    codes = [
        client.get(f"/missions/{unknown}/tasks").json()["detail"]["code"],
        client.get(f"/missions/{unrun}/tasks").json()["detail"]["code"],
        update(client, mission_id, "nope", True).json()["detail"]["code"],
    ]

    assert codes == ["mission_not_found", "action_plan_not_available", "task_not_found"]


def test_tasks_export_as_csv_excel_can_read(
    client: TestClient, mission_id: str
) -> None:
    first = board(client, mission_id)["tasks"][0]
    update(client, mission_id, first["id"], True)

    response = client.get(f"/missions/{mission_id}/export/tasks.csv")

    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert [row["狀態"] for row in rows] == ["已完成", "可以開始"]
    assert rows[1]["前置任務編號"] == first["id"]
    assert rows[1]["尚未完成的前置任務"] == ""


def test_csv_text_cannot_become_a_spreadsheet_formula(
    session: Session, client: TestClient, mission_id: str
) -> None:
    plan = session.scalars(select(ActionPlan)).one()
    plan.tasks_json = [{**plan.tasks_json[0], "title": '=HYPERLINK("x")'}]
    session.commit()

    content = client.get(f"/missions/{mission_id}/export/tasks.csv").text

    rows = list(csv.DictReader(io.StringIO(content.removeprefix("\ufeff"))))
    assert rows[0]["任務名稱"] == '\'=HYPERLINK("x")'


def test_the_markdown_report_quotes_stored_sources_and_labels_offline_output(
    client: TestClient, mission_id: str
) -> None:
    report = client.get(f"/missions/{mission_id}/export/report.md").text
    workspace = client.get(f"/missions/{mission_id}/workspace").json()

    assert "離線模式" in report
    assert "建議進行小規模實驗" in report
    assert all(source["url"] in report for source in workspace["sources"])
    assert all(card["id"] in report for card in workspace["evidence"])
    assert "| 搜尋資料 | 1 |" in report


def test_a_mission_without_a_plan_still_exports_a_report(client: TestClient) -> None:
    created = client.post("/missions", json={"title": "New", "goal": GOAL}).json()

    report = client.get(f"/missions/{created['id']}/export/report.md")
    tasks = client.get(f"/missions/{created['id']}/export/tasks.csv")

    assert report.status_code == 200
    assert "尚未執行" in report.text
    assert tasks.status_code == 404
