"""Demo Mode stays offline, labels itself, and runs from one request."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import demo as demo_api
from app.core.config import Settings, get_settings
from app.core.llm import MockLLMClient, get_llm_client
from app.services.workflow import WorkflowService


@pytest.fixture
def demo_mode(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def test_demo_mode_overrides_real_provider_settings() -> None:
    settings = Settings(
        demo_mode=True,
        mock_llm=False,
        mock_external_apis=False,
        llm_base_url="https://provider.invalid/v1",
        llm_api_key="unused",
        llm_model="unused",
    )

    assert isinstance(get_llm_client(settings), MockLLMClient)
    assert settings.uses_frozen_sources


def test_the_sample_is_refused_outside_demo_mode(client: TestClient) -> None:
    response = client.post("/demo/missions")

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "demo_mode_disabled"
    assert client.get("/missions").json() == []
    assert client.get("/demo").json()["demo_mode"] is False


def test_one_request_runs_the_sample_to_a_trackable_plan(
    demo_mode: None,
    client: TestClient,
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        demo_api,
        "run_workflow_in_background",
        lambda mission_id: WorkflowService(session).run_claimed(mission_id),
    )

    status = client.get("/demo").json()
    assert status["demo_mode"] and status["mock_llm"] and status["frozen_sources"]

    accepted = client.post("/demo/missions")
    assert accepted.status_code == 202
    mission_id = accepted.json()["mission_id"]

    workspace = client.get(f"/missions/{mission_id}/workspace").json()
    assert workspace["mission"]["status"] == "completed"
    assert workspace["mission"]["goal"] == status["sample"]["goal"]
    assert "並非 AI 推論" in workspace["action_plan"]["summary"]

    # Follow the plan to the end, always taking the first task that is ready.
    board = client.get(f"/missions/{mission_id}/tasks").json()
    assert board["total_count"] == 6
    most_ready = 0
    while ready := [task for task in board["tasks"] if task["state"] == "ready"]:
        most_ready = max(most_ready, len(ready))
        board = client.patch(
            f"/missions/{mission_id}/tasks/{ready[0]['id']}", json={"completed": True}
        ).json()
    assert board["progress_percent"] == 100
    assert most_ready > 1, "the demo should show work that can run side by side"
