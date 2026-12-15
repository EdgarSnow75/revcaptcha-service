import io
import random
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient

from revcaptcha.api import Models, create_app, read_audio
from revcaptcha.challenge import ANSWER_WINDOW, create_challenge
from revcaptcha.tests.fakes import FakeEmbedder, FakeTranscriber, wav_bytes

T0 = datetime(2026, 12, 8, 0, 0, tzinfo=UTC)


class FakeLoader:
    def __init__(self):
        self.calls = 0

    def __call__(self, settings):
        self.calls += 1
        return Models(FakeTranscriber("5G7LB"), FakeEmbedder([1.0, 0.0]))


@pytest.fixture
def client(loader):
    with TestClient(
        create_app(clock=lambda: T0, rng=random.Random(7), load_models=loader)
    ) as t:
        yield t


@pytest.fixture
def loader():
    fakeloader = FakeLoader()
    return fakeloader


# GET("/health")
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_models(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["models_loaded"] is True
    assert response.json()["models_load_seconds"] >= 0


def test_check_calls(client, loader):
    client.get("/health")
    client.get("/health")
    client.get("/health")
    assert loader.calls == 1


def test_health_without_lifespan(loader):
    client = TestClient(
        create_app(clock=lambda: T0, rng=random.Random(7), load_models=loader)
    )
    body = client.get("/health").json()
    print(body)
    assert body["models_loaded"] is False
    assert body["models_load_seconds"] is None
    assert loader.calls == 0


def test_create_user(client):
    response = client.post("/users", json={"username": "edgar"})
    body = response.json()
    assert response.status_code == 201
    assert body["username"] == "edgar"
    assert datetime.fromisoformat(body["created_at"]) == T0
    assert not body["enrolled"]


@pytest.mark.parametrize("name", ["Edgar!", "edgar\n"])
def test_create_user_bad_name(client, name):
    response = client.post("/users", json={"username": name})
    assert response.status_code == 422


def test_create_user_taken(client):
    response = client.post("/users", json={"username": "edgar"})
    response = client.post("/users", json={"username": "edgar"})
    assert response.status_code == 409
    assert response.json()["detail"] == "user edgar already exists"


def test_get_user(client):
    client.post("/users", json={"username": "edgar"})
    response = client.get("/users/edgar")
    body = response.json()
    assert response.status_code == 200
    assert body["username"] == "edgar"
    assert not body["enrolled"]


def test_get_bad_user_name(client):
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


def test_challenge_length(client):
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


# Test Upload
def test_upload_file():
    uploaded = UploadFile(file=io.BytesIO(wav_bytes()), filename="a.wav")
    audio = read_audio(uploaded, 10_000_000, "clip 1 of 5")
    assert audio.size == 16000
    assert uploaded.size is None


def test_bytes_nu():
    uploaded = UploadFile(file=io.BytesIO(bytes(101)), filename="aa.wav")
    with pytest.raises(HTTPException) as excinfo:
        read_audio(uploaded, 100, "clip 2 of 5")
    assert excinfo.value.status_code == 413


def test_text_bytes():
    uploaded = UploadFile(file=io.BytesIO(wav_bytes(20)), filename="aaa.wav")
    with pytest.raises(HTTPException) as excinfo:
        read_audio(
            uploaded,
            10_000_000,
            "clip 3 of 5",
        )
    assert excinfo.value.status_code == 422
