import io
import logging
import random
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient

from revcaptcha.api import Models, create_app, read_audio
from revcaptcha.challenge import ANSWER_WINDOW, create_challenge
from revcaptcha.speaker import MODEL_NAME
from revcaptcha.tests.fakes import FakeClock, FakeEmbedder, FakeTranscriber, wav_bytes
from revcaptcha.verify import Outcome

T0 = datetime(2026, 12, 8, 0, 0, tzinfo=UTC)


# Fakes
class FakeLoader:
    def __init__(self, models):
        self.calls = 0
        self.models = models

    def __call__(self, settings):
        self.calls += 1
        return self.models


# Fixtures
@pytest.fixture
def client(loader, clock):
    with TestClient(
        create_app(clock=clock, rng=random.Random(7), load_models=loader)
    ) as t:
        yield t


@pytest.fixture
def loader(fakes):
    fakeloader = FakeLoader(fakes)
    return fakeloader


@pytest.fixture
def clock():
    fakeclock = FakeClock(T0)
    return fakeclock


@pytest.fixture
def fakes():
    return Models(FakeTranscriber("hello there"), FakeEmbedder([0.6, 0.8]))


# Helpers
def clips(n):
    clips = []
    for i in range(n):
        clip = ("clips", (f"clip{i}.wav", wav_bytes(), "audio/wav"))
        clips.append(clip)
    return clips


def make_user(client, enroll=True, name="edgar"):
    client.post("/users", json={"username": name})
    if enroll:
        enroll_res = client.post("/enroll", data={"username": name}, files=clips(5))
        assert enroll_res.status_code == 201, enroll_res.text


def issue(client, name="edgar"):
    response = client.post("/challenges", json={"username": name})
    assert response.status_code == 201
    return response.json()


def verify(client, challenge, audio=None):
    if audio is None:
        audio = wav_bytes(2.0)
    response = client.post(
        "/verify",
        data={"challenge_id": challenge["challenge_id"]},
        files={"audio": ("answer.wav", audio, "audio/wav")},
    )
    return response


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


# Challenges


def test_create_challenge(client):
    make_user(client)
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
    make_user(client)
    response1 = client.post("/challenges", json={"username": "edgar"})
    response2 = client.post("/challenges", json={"username": "edgar"})
    body1 = response1.json()
    body2 = response2.json()
    assert body1["challenge_id"] != body2["challenge_id"]


def test_challenge_not_enrolled(client):
    make_user(client, enroll=False)
    response = client.post("/challenges", json={"username": "edgar"})
    assert response.status_code == 409
    assert response.json()["detail"] == "user edgar not enrolled yet"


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
    uploaded = UploadFile(file=io.BytesIO(b"hello there"), filename="aaa.wav")
    with pytest.raises(HTTPException) as excinfo:
        read_audio(
            uploaded,
            10_000_000,
            "clip 3 of 5",
        )
    assert excinfo.value.status_code == 422
    assert excinfo.value.detail.startswith("clip 3 of 5:")


# Enroll
def test_enroll(client, fakes):
    client.post("/users", json={"username": "edgar"})
    response = client.post("/enroll", data={"username": "edgar"}, files=clips(5))
    user_profile = client.app.state.store.profiles["edgar"]
    assert response.status_code == 201
    assert response.json()["username"] == "edgar"
    assert response.json()["clips"] == 5
    assert client.get("/users/edgar").json()["enrolled"]
    assert fakes.embedder.calls == 5
    assert user_profile.profile.tolist() == pytest.approx([0.6, 0.8])
    assert user_profile.model == MODEL_NAME
    assert user_profile.clips == 5
    assert user_profile.created_at == T0


def test_enrolled_already(client):
    make_user(client, enroll=True)
    response = client.post("/enroll", data={"username": "edgar"}, files=clips(5))
    assert response.status_code == 409
    assert response.json()["detail"] == "user edgar already enrolled"


def test_enroll_unknown(client):
    response = client.post("/enroll", data={"username": "nobody"}, files=clips(5))
    assert response.status_code == 404
    assert response.json()["detail"] == "user nobody not found"


def test_enroll_10(client):
    make_user(client, enroll=False, name="second")
    response = client.post("/enroll", data={"username": "second"}, files=clips(10))
    assert response.status_code == 201
    assert response.json()["clips"] == 10


@pytest.mark.parametrize("n", [4, 7, 11])
def test_enroll_wrong_count_clips(n, client):
    make_user(client, enroll=False)
    response = client.post("/enroll", data={"username": "edgar"}, files=clips(n))
    assert response.status_code == 422
    assert response.json()["detail"] == f"Send 5 or 10 clips, not {n}"


def test_enroll_not_audio(client, fakes):
    make_user(client, enroll=False)
    files = clips(5)
    files[2] = ("clips", (f"clip{3}.wav", b"hello there", "audio/wav"))
    response = client.post("/enroll", data={"username": "edgar"}, files=files)
    assert response.status_code == 422
    assert response.json()["detail"] == "clip 3 out of 5: Audio file cannot be read"
    assert client.get("/users/edgar").json()["enrolled"] is False
    assert fakes.embedder.calls == 0


def test_enroll_too_short(client):
    make_user(client, enroll=False)
    files = clips(5)
    files[0] = ("clips", (f"clip{1}.wav", wav_bytes(0.2), "audio/wav"))
    response = client.post("/enroll", data={"username": "edgar"}, files=files)
    assert response.status_code == 422
    assert (
        response.json()["detail"]
        == "clip 1 out of 5: The audio is too short. The audio must be between 0.5s and 15.0s"
    )
    assert client.get("/users/edgar").json()["enrolled"] is False


def test_enroll_too_big(client):
    make_user(client, enroll=False)
    files = clips(5)
    files[3] = ("clips", (f"clip{4}.wav", bytes(8 * 1024 * 1024 + 1), "audio/wav"))
    response = client.post("/enroll", data={"username": "edgar"}, files=files)
    assert response.status_code == 413
    assert response.json()["detail"] == "clip 4 out of 5: larger than 8388608 bytes"
    assert client.get("/users/edgar").json()["enrolled"] is False


def test_enroll_bad_name(client):
    make_user(client, enroll=False)
    response = client.post("/enroll", data={"username": "Edgar!"}, files=clips(5))
    assert response.status_code == 422


# Verify
def test_verify_right(client, fakes):
    make_user(client)
    challenge = issue(client)
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([1.0, 0.0])
    response = verify(client, challenge)
    assert response.status_code == 200
    assert response.json() == {"outcome": "accepted"}
    assert len(client.app.state.store.attempts) == 1
    assert client.app.state.store.attempts[0].outcome == Outcome.ACCEPTED
    assert client.app.state.store.attempts[0].score == pytest.approx(0.6)
    assert client.app.state.store.attempts[0].at == T0


def test_verify_wrong_code(client, fakes):
    make_user(client)
    challenge = issue(client)
    fakes.transcriber.text = "hello there"
    fakes.embedder.vc = np.array([1.0, 0.0])
    calls_before = fakes.embedder.calls
    response = verify(client, challenge)
    assert response.status_code == 200
    assert response.json() == {"outcome": "rejected"}
    assert client.app.state.store.attempts[0].outcome == Outcome.GATE_REJECTED
    assert client.app.state.store.attempts[0].score == None
    assert fakes.embedder.calls == calls_before


def test_verify_other_voice(client, fakes):
    make_user(client)
    challenge = issue(client)
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([-0.1, 0.0])
    calls_before = fakes.embedder.calls
    response = verify(client, challenge)
    assert response.status_code == 200
    assert response.json() == {"outcome": "rejected"}
    assert client.app.state.store.attempts[0].outcome == Outcome.SPEAKER_REJECTED
    assert client.app.state.store.attempts[0].score == pytest.approx(-0.6, abs=1e-3)
    assert fakes.embedder.calls == calls_before + 1


def test_verify_threshold_by_size(client, fakes):
    make_user(client, enroll=False, name="second")
    files = clips(10)
    client.post("/enroll", data={"username": "second"}, files=files)
    challenge = issue(client, name="second")
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([-0.3381, 0.9411])
    calls_before = fakes.embedder.calls
    response = verify(client, challenge)
    assert response.status_code == 200
    assert response.json() == {"outcome": "rejected"}
    assert client.app.state.store.attempts[0].outcome == Outcome.SPEAKER_REJECTED
    assert client.app.state.store.attempts[0].score == pytest.approx(0.5500, abs=1e-3)
    assert fakes.embedder.calls == calls_before + 1


def test_verify_late(client, fakes, clock):
    make_user(client)
    challenge = issue(client)
    clock.now += timedelta(seconds=11)
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([1.0, 0.0])
    response = verify(client, challenge)
    assert response.status_code == 200
    assert response.json() == {"outcome": "expired"}
    assert client.app.state.store.attempts[0].outcome == Outcome.EXPIRED
    assert fakes.transcriber.calls == 0


def test_verify_same_twice(client, fakes):
    make_user(client)
    challenge = issue(client)
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([1.0, 0.0])
    verify(client, challenge)
    response = verify(client, challenge)
    assert response.status_code == 404
    assert response.json() == {"detail": "unknown or already used challenge"}
    assert len(client.app.state.store.attempts) == 1


def test_verify_unknown_challenge(client):
    response = verify(client, {"challenge_id": "A" * 22})
    assert response.status_code == 404
    assert response.json() == {"detail": "unknown or already used challenge"}


def test_verify_malformed_id(client):
    response = verify(client, {"challenge_id": "short"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "string_pattern_mismatch"
    assert response.json()["detail"][0]["loc"] == ["body", "challenge_id"]


def test_verify_junk_audio_then_real(client, fakes):
    make_user(client)
    challenge = issue(client)
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([1.0, 0.0])
    response1 = verify(client, challenge, b"hello there")
    assert response1.status_code == 422
    response2 = verify(client, challenge)
    assert response2.status_code == 200
    assert len(client.app.state.store.attempts) == 1


def test_verify_outcome(client, fakes):
    make_user(client)
    challenge = issue(client)
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([1.0, 0.0])
    response = verify(client, challenge)
    assert response.status_code == 200
    assert list(response.json()) == ["outcome"]


# Logging
def test_verify_log(caplog, client, fakes):
    caplog.set_level(logging.INFO, logger="revcaptcha.api")
    make_user(client)
    challenge = issue(client)
    fakes.transcriber.text = challenge["code"]
    fakes.embedder.vc = np.array([1.0, 0.0])
    response = verify(client, challenge)
    info_records = [record for record in caplog.records if record.levelname == "INFO"]
    assert response.status_code == 200
    assert len(client.app.state.store.attempts) == 1
    assert len(info_records) == 1
    assert "edgar" in info_records[0].getMessage()
    assert "accepted" in info_records[0].getMessage()
    verify(client, challenge)
    warning_records = [
        record for record in caplog.records if record.levelname == "WARNING"
    ]
    assert len(warning_records) == 1
    assert challenge["challenge_id"] in warning_records[0].getMessage()


# Lockout
def test_lockout(client):
    make_user(client)
    kept = issue(client)
    for _ in range(3):
        assert verify(client, issue(client)).json()["outcome"] == "rejected"
    response = client.post("/challenges", json={"username": "edgar"})
    assert response.status_code == 403
    assert verify(client, kept).status_code == 403
    assert client.get("/users/edgar").status_code == 200


def test_lockout_success_between_fails(client, fakes):
    make_user(client)
    for _ in range(2):
        assert verify(client, issue(client)).json()["outcome"] == "rejected"
    kept = issue(client)
    fakes.transcriber.text = kept["code"]
    assert verify(client, kept).json()["outcome"] == "accepted"
    fakes.transcriber.text = "hello there"
    for _ in range(3):
        assert verify(client, issue(client)).json()["outcome"] == "rejected"
    response = client.post("/challenges", json={"username": "edgar"})
    assert response.status_code == 403
    assert client.get("/users/edgar").status_code == 200


def test_lockout_three_expired(client, clock):
    make_user(client)
    for _ in range(3):
        code = issue(client)
        clock.now += timedelta(seconds=11)
        response = verify(client, code)
        assert response.json()["outcome"] == "expired"
    kept = issue(client)
    response = verify(client, kept)
    assert response.status_code == 200
    assert client.get("/users/edgar").status_code == 200
