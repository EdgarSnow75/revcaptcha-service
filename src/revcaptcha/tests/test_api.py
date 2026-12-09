from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from revcaptcha.api import app

T0 = datetime(2026, 12, 8, 0, 0, tzinfo=UTC)


@pytest.fixture
def client():
    with TestClient(app) as t:
        yield t


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"health": "ok"}
