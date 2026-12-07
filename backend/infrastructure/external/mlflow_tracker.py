"""MLflow tracking via REST API (B11) — no SDK dependency, fail-soft.

Logs each agent decision as a run in the "contract-agent" experiment.
Any transport/HTTP/payload failure returns "" (the decision row simply
carries an empty mlflow_run_id) — tracking must never break dispatch.
"""

import time
from typing import Any

import httpx

from backend.core.logging import get_logger
from backend.domain.entities import AgentDecision

logger = get_logger(__name__)


class HttpMlflowTracker:
    def __init__(
        self,
        *,
        base_url: str,
        experiment_name: str = "contract-agent",
        timeout_seconds: float = 2.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._experiment_name = experiment_name
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._experiment_id: str | None = None

    def log_decision(self, decision: AgentDecision) -> str:
        try:
            experiment_id = self._ensure_experiment()
            run_id = self._create_run(experiment_id, decision)
            self._log_batch(run_id, decision)
            return run_id
        except Exception as exc:  # fail-soft by design (tracking is observability)
            logger.warning("mlflow_log_failed", error=str(exc))
            return ""

    def _post(self, path: str, payload: dict[str, Any]) -> httpx.Response:
        with httpx.Client(transport=self._transport, timeout=self._timeout_seconds) as client:
            return client.post(f"{self._base_url}{path}", json=payload)

    def _ensure_experiment(self) -> str:
        if self._experiment_id is not None:
            return self._experiment_id
        found = self._post(
            "/api/2.0/mlflow/experiments/get-by-name", {"experiment_name": self._experiment_name}
        )
        if found.status_code == 200:
            self._experiment_id = str(found.json()["experiment"]["experiment_id"])
            return self._experiment_id
        created = self._post("/api/2.0/mlflow/experiments/create", {"name": self._experiment_name})
        if created.status_code != 200:
            raise RuntimeError(f"mlflow experiment create http {created.status_code}")
        self._experiment_id = str(created.json()["experiment_id"])
        return self._experiment_id

    def _create_run(self, experiment_id: str, decision: AgentDecision) -> str:
        response = self._post(
            "/api/2.0/mlflow/runs/create",
            {
                "experiment_id": experiment_id,
                "run_name": f"decision-{decision.id}",
                "tags": [
                    {"key": "outcome", "value": decision.outcome},
                    {"key": "prompt_version", "value": decision.prompt_version},
                ],
            },
        )
        if response.status_code != 200:
            raise RuntimeError(f"mlflow run create http {response.status_code}")
        return str(response.json()["run"]["info"]["run_id"])

    def _log_batch(self, run_id: str, decision: AgentDecision) -> None:
        template = ""
        for call in decision.tool_calls:
            if isinstance(call, dict) and call.get("template"):
                template = str(call["template"])
        response = self._post(
            "/api/2.0/mlflow/runs/log-batch",
            {
                "run_id": run_id,
                "params": [
                    {"key": "channel", "value": decision.chosen_channel.value},
                    {"key": "outcome", "value": decision.outcome},
                    {"key": "prompt_version", "value": decision.prompt_version},
                    {"key": "llm_model", "value": decision.llm_model},
                    {"key": "template", "value": template},
                ],
                "metrics": [
                    {
                        "key": "temperature",
                        "value": decision.temperature,
                        "timestamp": int(time.time() * 1000),
                        "step": 0,
                    }
                ],
                "tags": [{"key": "contract_id", "value": str(decision.contract_id)}],
            },
        )
        if response.status_code != 200:
            raise RuntimeError(f"mlflow log-batch http {response.status_code}")
