import random
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from revcaptcha.api import create_app
from revcaptcha.challenge import ANSWER_WINDOW, create_challenge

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


def test_create_challenge(client):
    client.post("/users", json={"username": "edgar"})
    response = client.post("/challenges", json={"username": "edgar"})
    body = response.json()
    expected = create_challenge(random.Random(7), T0)
    assert response.status_code == 201
    assert body["code"] == expected.code
    assert datetime.fromisoformat(body["expires_at"]) == T0 + ANSWER_WINDOW
    assert client.app.state.store.challenges[body["challenge_id"]].username == "edgar"


def test_challenge_unknown_user(client):
    response = client.post("/challenges", json={"username": "nobody"})
    body = response.json()
    assert response.status_code == 404
    assert body["detail"] == "user nobody not found"


def test_challenge_bad_name(client):
    response = client.post("/challenges", json={"username": "Edgar!"})
    assert response.status_code == 422


def test_challeng_length(client):
    client.post("/users", json={"username": "edgar"})
    response = client.post("/challenges", json={"username": "edgar", "length": 1})
    assert response.status_code == 422


def test_two_challenges(client):
    client.post("/users", json={"username": "edgar"})
    response1 = client.post("/challenges", json={"username": "edgar"})
    response2 = client.post("/challenges", json={"username": "edgar"})
    body1 = response1.json()
    body2 = response2.json()
    assert body1["challenge_id"] != body2["challenge_id"]
