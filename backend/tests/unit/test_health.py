"""B1 health/metrics/error-envelope gates (shape-level: no Docker assumed)."""

from fastapi.testclient import TestClient


def test_healthz_returns_ok(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_200_with_component_flags(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "degraded"}
    components = body["components"]
    assert set(components.keys()) == {"db", "kafka", "redis", "smtp", "llm"}
    assert all(isinstance(value, bool) for value in components.values())
    # Fake LLM adapter counts as ready in the skeleton (real probe lands in B9).
    assert components["llm"] is True


def test_component_health_endpoints_shape(client: TestClient) -> None:
    expectations = {
        "/health/db": "db",
        "/health/kafka": "kafka",
        "/health/redis": "redis",
        "/health/llm": "llm",
    }
    for path, key in expectations.items():
        response = client.get(path)
        assert response.status_code == 200, path
        body = response.json()
        assert isinstance(body[key], bool), path
        assert body["status"] in {"ok", "degraded"}, path


def test_health_llm_reports_fake_adapter(client: TestClient) -> None:
    body = client.get("/health/llm").json()
    assert body["adapter"] == "fake"
    assert body["model"] == "deepseek-v4.1-flash-free"


def test_metrics_exposes_http_requests_total(client: TestClient) -> None:
    # One instrumented request first so the counter series exists.
    assert client.get("/healthz").status_code == 200
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "http_requests_total" in response.text


def test_request_id_header_and_context(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.headers.get("x-request-id")


def test_error_envelope_for_404(client: TestClient) -> None:
    response = client.get("/definitely-not-a-route")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "NOT_FOUND"
    assert error["message"]
    assert error["request_id"] != "unknown"
