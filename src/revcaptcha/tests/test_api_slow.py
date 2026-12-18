import io
import random
import secrets
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from revcaptcha.api import Models, create_app
from revcaptcha.audio import load_audio
from revcaptcha.challenge import ANSWER_WINDOW, Challenge

DATA = Path(__file__).parent / "data"


@pytest.fixture
def slow_client(whisper_model_fixture, embedder_model_fixture):
    with TestClient(
        create_app(
            rng=random.Random(7),
            load_models=lambda settings: Models(
                whisper_model_fixture, embedder_model_fixture
            ),
        )
    ) as client:
        yield client


@pytest.mark.slow
def test_api_real_model(slow_client):
    # Test user and enrollment with real models
    slow_client.post("/users", json={"username": "second"})
    clips_list = sorted(DATA.glob("cce7416f_*.wav"))[:5]
    user_clips = []
    for i in range(len(clips_list)):
        clip = (
            "clips",
            (f"{clips_list[i].name}", clips_list[i].read_bytes(), "audio/wav"),
        )
        user_clips.append(clip)
    response = slow_client.post("/enroll", data={"username": "second"}, files=user_clips)
    assert response.status_code == 201, response.text

    # Test with a spoken code: 78578
    clip_seven = load_audio(DATA / "004ae714_seven.wav")
    clip_eight = load_audio(DATA / "004ae714_eight.wav")
    clip_five = load_audio(DATA / "00b01445_five.wav")
    joined_clips = np.concatenate(
        (clip_seven, clip_eight, clip_five, clip_seven, clip_eight), axis=0
    )
    buf = io.BytesIO()
    sf.write(buf, joined_clips, 16000, format="WAV")
    wav = buf.getvalue()
    now = datetime.now(UTC)
    challenge = Challenge(
        id=secrets.token_urlsafe(16),
        code="78578",
        issued_at=now,
        expires_at=now + ANSWER_WINDOW,
    )
    slow_client.app.state.store.add_challenge(challenge, "second")
    response = slow_client.post(
        "/verify",
        data={"challenge_id": challenge.id},
        files={"audio": ("answer.wav", wav, "audio/wav")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["outcome"] in ("accepted", "rejected")
    attempts = slow_client.app.state.store.attempts
    assert len(attempts) == 1
    assert attempts[0].transcript is not None
