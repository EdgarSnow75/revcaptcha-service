import random
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from revcaptcha.api import create_app

T0 = datetime(2026, 12, 8, 0, 0, tzinfo=UTC)


@pytest.fixture
def client():
    with TestClient(create_app(clock=lambda: T0, rng=random.Random(7))) as t:
        yield t


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"health": "ok"}


def test_create_user(client):
    response = client.post("/users", json={"username": "edgar"})
    body = response.json()
    assert response.status_code == 201
    assert body["username"] == "edgar"
    assert datetime.fromisoformat(body["created_at"]) == T0
    assert not body["enrolled"]


@pytest.mark.parametrize("name", ["Edgar!", "edgar\n"])
def test_create_bad_user_name(client, name):
    response = client.post("/users", json={"username": name})
    assert response.status_code == 422


@pytest.mark.parametrize("fname, sname", [["edgar", "edgar"]])
def test_user_name_taken(client, fname, sname):
    response = client.post("/users", json={"username": fname})
    response = client.post("/users", json={"username": sname})
    assert response.status_code == 409


def test_get_user(client):
    client.post("/users", json={"username": "edgar"})
    response = client.get("/users/edgar")
    assert response.status_code == 200


def test_get_bad_user(client):
    client.post("/users", json={"username": "edgar"})
    response = client.get("/users/Edgar!")
    assert response.status_code == 422


def test_get_user_unknown(client):
    client.post("/users", json={"username": "edgar"})
    response = client.get("/users/nobody")
    assert response.status_code == 404
    assert response.json()["detail"] == "user nobody not found"


def test_create_user_extra_field(client):
    response = client.post("/users", json={"username": "edgar", "admin": True})
    assert response.status_code == 422
