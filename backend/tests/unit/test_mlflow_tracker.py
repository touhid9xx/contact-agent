"""HttpMlflowTracker: REST sequence via MockTransport + fail-soft behavior."""

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from backend.domain.entities import AgentDecision
from backend.domain.value_objects import Channel
from backend.infrastructure.external.mlflow_tracker import HttpMlflowTracker


def _decision() -> AgentDecision:
    return AgentDecision(
        id=uuid4(),
        contract_id=uuid4(),
        chosen_channel=Channel.EMAIL,
        reasoning="r",
        tool_calls=[{"tool": "llm_chat", "prompt_version": "channel-v1", "template": "T-14"}],
        outcome="llm",
        prompt_version="channel-v1",
        llm_model="fake",
        temperature=0.0,
        llm_base_url="fake://local",
        mlflow_run_id="",
        created_at=datetime.now(UTC),
    )


def test_logs_run_with_params_batch() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content)
        calls.append((path, body))
        if path.endswith("/experiments/get-by-name"):
            return httpx.Response(404, json={})
        if path.endswith("/experiments/create"):
            return httpx.Response(200, json={"experiment_id": "42"})
        if path.endswith("/runs/create"):
            return httpx.Response(200, json={"run": {"info": {"run_id": "run-123"}}})
        if path.endswith("/runs/log-batch"):
            return httpx.Response(200, json={})
        return httpx.Response(404, json={})

    tracker = HttpMlflowTracker(
        base_url="http://mlflow.test:5000", transport=httpx.MockTransport(handler)
    )

    run_id = tracker.log_decision(_decision())

    assert run_id == "run-123"
    paths = [path for path, _body in calls]
    assert paths == [
        "/api/2.0/mlflow/experiments/get-by-name",
        "/api/2.0/mlflow/experiments/create",
        "/api/2.0/mlflow/runs/create",
        "/api/2.0/mlflow/runs/log-batch",
    ]
    batch = calls[-1][1]
    param_keys = {p["key"] for p in batch["params"]}
    assert {"channel", "outcome", "prompt_version", "llm_model", "template"} <= param_keys
    assert batch["metrics"][0]["key"] == "temperature"


def test_existing_experiment_is_reused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/experiments/get-by-name"):
            return httpx.Response(200, json={"experiment": {"experiment_id": "7"}})
        if path.endswith("/runs/create"):
            return httpx.Response(200, json={"run": {"info": {"run_id": "run-9"}}})
        return httpx.Response(200, json={})

    tracker = HttpMlflowTracker(
        base_url="http://mlflow.test:5000", transport=httpx.MockTransport(handler)
    )
    assert tracker.log_decision(_decision()) == "run-9"
    # Cached experiment id: second call skips get-by-name.
    assert tracker.log_decision(_decision()) == "run-9"


def test_http_failure_fails_soft_to_empty() -> None:
    tracker = HttpMlflowTracker(
        base_url="http://mlflow.test:5000",
        transport=httpx.MockTransport(lambda request: httpx.Response(500, json={})),
    )
    assert tracker.log_decision(_decision()) == ""


def test_transport_error_fails_soft_to_empty() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    tracker = HttpMlflowTracker(
        base_url="http://mlflow.test:5000", transport=httpx.MockTransport(handler)
    )
    assert tracker.log_decision(_decision()) == ""
