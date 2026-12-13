from unittest.mock import MagicMock, patch

import pytest
from flask import Flask
from routes.updates import updates_bp

MODULE = "routes.updates"


@pytest.fixture
def client():
    app = Flask(__name__)
    app.register_blueprint(updates_bp)
    return app.test_client()


@pytest.mark.parametrize("url", ["/download", "/download?year="])
def test_missing_year_returns_bad_request_without_scheduling(url, client):
    with patch(f"{MODULE}.sync_dividend_history_task.delay") as delay:
        response = client.get(url)

    assert response.status_code == 400
    assert response.get_json() == {
        "error": "Missing required Query String parameter: 'year'"
    }
    delay.assert_not_called()


def test_year_requests_async_dividend_history_download(client):
    task = MagicMock(id="task-123")
    with patch(
        f"{MODULE}.sync_dividend_history_task.delay", return_value=task
    ) as delay:
        response = client.get("/download?year=2024")

    assert response.status_code == 202
    assert response.get_json() == {
        "status": "processing",
        "message": "Dividend history download started for year 2024",
        "task_id": "task-123",
    }
    delay.assert_called_once_with(2024)