import io
import random
import secrets
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import numpy as np
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse

from revcaptcha.asr import WhisperTranscriber
from revcaptcha.audio import AudioError, load_audio
from revcaptcha.challenge import create_challenge
from revcaptcha.memory import AlreadyExists, MemoryStore, NotFound
from revcaptcha.schemas import ChallengeCreate, ChallengeOut, UserCreate, UserOut
from revcaptcha.speaker import CamppEmbedder
from revcaptcha.store import USERNAME_PATTERN

router = APIRouter()


# Dependencies
def get_store(request: Request) -> MemoryStore:
    return request.app.state.store


def get_clock(request: Request) -> Callable[[], datetime]:
    return request.app.state.clock


def get_rng(request: Request) -> random.Random:
    return request.app.state.rng


# Alias
Store = Annotated[MemoryStore, Depends(get_store)]

Clock = Annotated[Callable[[], datetime], Depends(get_clock)]

Rng = Annotated[random.Random, Depends(get_rng)]


@dataclass(frozen=True)
class Settings:
    whisper_model: str = "small"
    campp_dir: Path = Path("models/campplus")
    max_upload_bytes: int = 8 * 1024 * 1024


@dataclass(frozen=True)
class Models:
    transcriber: WhisperTranscriber
    embedder: CamppEmbedder


def utc_now() -> datetime:
    return datetime.now(UTC)


def load_real_models(settings: Settings) -> Models:
    whisper = WhisperTranscriber(model_name=settings.whisper_model)
    campp = CamppEmbedder(model_dir=settings.campp_dir)
    models = Models(whisper, campp)
    return models


def create_app(
    settings=None,
    *,
    clock=None,
    rng=None,
    load_models=load_real_models,
) -> FastAPI:
    if settings is None:
        settings = Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        start = time.perf_counter()
        app.state.models = load_models(settings)
        app.state.models_load_seconds = time.perf_counter() - start
        yield
        del app.state.models
        del app.state.models_load_seconds

    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings
    app.state.store = MemoryStore()

    if clock is not None:
        app.state.clock = clock
    else:
        app.state.clock = utc_now

    if rng is not None:
        app.state.rng = rng
    else:
        app.state.rng = secrets.SystemRandom()

    app.include_router(router)

    @app.exception_handler(NotFound)
    def not_found(request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(AlreadyExists)
    def already_exists(request: Request, exc: AlreadyExists) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    return app


@router.get("/health")
def health(request: Request):
    models = getattr(request.app.state, "models", None)
    model_load_seconds = getattr(request.app.state, "models_load_seconds", None)
    return {
        "status": "ok",
        "models_loaded": models is not None,
        "models_load_seconds": model_load_seconds,
    }


@router.post("/users", status_code=201)
def create_user(store: Store, clock: Clock, body: UserCreate) -> UserOut:
    user = store.add_user(body.username, clock())
    userout = UserOut(username=user.username, created_at=user.created_at, enrolled=False)
    return userout


@router.get("/users/{username}")
def read_user(
    username: Annotated[str, PathParam(pattern=USERNAME_PATTERN)], store: Store
) -> UserOut:
    user = store.get_user(username=username)
    userout = UserOut(username=user.username, created_at=user.created_at, enrolled=False)
    return userout


@router.post("/challenges", status_code=201)
def create_challenge_route(
    body: ChallengeCreate,
    store: Store,
    clock: Clock,
    rng: Rng,
) -> ChallengeOut:
    user = store.get_user(body.username)
    challenge = create_challenge(rng, clock())
    store.add_challenge(challenge, user.username)
    return ChallengeOut(
        challenge_id=challenge.id, code=challenge.code, expires_at=challenge.expires_at
    )


def read_audio(upload, max_bytes, label) -> np.ndarray:
    data = upload.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413, detail=f"{label}: larger than {max_bytes} bytes"
        )
    try:
        audio = load_audio(io.BytesIO(data))
    except AudioError as err:
        raise HTTPException(status_code=422, detail=f"{label}: {err}") from err
    return audio


app = create_app()
