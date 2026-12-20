import io
import logging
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
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse

from revcaptcha.asr import WhisperTranscriber
from revcaptcha.audio import AudioError, load_audio
from revcaptcha.challenge import create_challenge
from revcaptcha.memory import (
    AlreadyExists,
    AttemptRecord,
    LockedOut,
    MemoryStore,
    NotEnrolled,
    NotFound,
    ProfileRecord,
)
from revcaptcha.schemas import (
    ChallengeCreate,
    ChallengeOut,
    EnrollOut,
    UserCreate,
    UserOut,
    VerifyOut,
)
from revcaptcha.scoring import build_profile, threshold_for
from revcaptcha.speaker import MODEL_NAME, CamppEmbedder
from revcaptcha.store import CHALLENGE_ID_PATTERN, USERNAME_PATTERN
from revcaptcha.verify import Outcome, verify_attempt

router = APIRouter()

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    whisper_model: str = "small"
    campp_dir: Path = Path("models/campplus")
    max_upload_bytes: int = 8 * 1024 * 1024
    max_failures: int = 3


@dataclass(frozen=True)
class Models:
    transcriber: WhisperTranscriber
    embedder: CamppEmbedder


# Dependencies
def get_store(request: Request) -> MemoryStore:
    return request.app.state.store


def get_clock(request: Request) -> Callable[[], datetime]:
    return request.app.state.clock


def get_rng(request: Request) -> random.Random:
    return request.app.state.rng


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_models(request: Request) -> Models:
    return request.app.state.models


# Alias
Store = Annotated[MemoryStore, Depends(get_store)]

Clock = Annotated[Callable[[], datetime], Depends(get_clock)]

Rng = Annotated[random.Random, Depends(get_rng)]

AppSettings = Annotated[Settings, Depends(get_settings)]

AppModels = Annotated[Models, Depends(get_models)]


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
        logging.basicConfig(level=logging.INFO)
        app.state.models = load_models(settings)
        app.state.models_load_seconds = time.perf_counter() - start
        yield
        del app.state.models
        del app.state.models_load_seconds

    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings
    app.state.store = MemoryStore(max_failures=settings.max_failures)

    if clock is not None:
        app.state.clock = clock
    else:
        app.state.clock = utc_now

    if rng is not None:
        app.state.rng = rng
    else:
        app.state.rng = secrets.SystemRandom()

    app.include_router(router)

    @app.exception_handler(AlreadyExists)
    def already_exists(request: Request, exc: AlreadyExists) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(NotFound)
    def not_found(request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(NotEnrolled)
    def not_enrolled(request: Request, exc: NotEnrolled) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(LockedOut)
    def locked_out(request: Request, exc: LockedOut) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    return app


# Health
@router.get("/health")
def health(request: Request):
    models = getattr(request.app.state, "models", None)
    model_load_seconds = getattr(request.app.state, "models_load_seconds", None)
    return {
        "status": "ok",
        "models_loaded": models is not None,
        "models_load_seconds": model_load_seconds,
    }


# Users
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
    userout = UserOut(
        username=user.username,
        created_at=user.created_at,
        enrolled=store.has_profile(username),
    )
    return userout


# Challenges
@router.post("/challenges", status_code=201)
def create_challenge_route(
    body: ChallengeCreate,
    store: Store,
    clock: Clock,
    rng: Rng,
) -> ChallengeOut:
    user = store.get_user(body.username)
    if not store.has_profile(user.username):
        raise NotEnrolled(f"user {user.username} not enrolled yet")
    if store.is_locked_out(user.username):
        raise LockedOut(f"user {user.username} has exceeded their retry limit")
    challenge = create_challenge(rng, clock())
    store.add_challenge(challenge, user.username)
    return ChallengeOut(
        challenge_id=challenge.id, code=challenge.code, expires_at=challenge.expires_at
    )


# Enroll
@router.post("/enroll", status_code=201)
def enroll_user(
    username: Annotated[str, Form(pattern=USERNAME_PATTERN)],
    clips: Annotated[list[UploadFile], File()],
    store: Store,
    clock: Clock,
    settings: AppSettings,
    models: AppModels,
) -> EnrollOut:
    try:
        threshold_for(len(clips))
    except ValueError:
        raise HTTPException(
            status_code=422, detail=f"Send 5 or 10 clips, not {len(clips)}"
        )
    user = store.get_user(username)
    if store.has_profile(user.username):
        raise AlreadyExists(f"user {user.username} already enrolled")
    enrollment_clips = []
    for index, clip in enumerate(clips, start=1):
        clip_audio = read_audio(
            clip, settings.max_upload_bytes, f"clip {index} out of {len(clips)}"
        )
        enrollment_clips.append(clip_audio)
    embeddings = []
    for clip in enrollment_clips:
        embedding = models.embedder.embed(clip)
        embeddings.append(embedding)
    profile = build_profile(embeddings)
    profile_record = ProfileRecord(
        profile=profile, model=MODEL_NAME, clips=len(clips), created_at=clock()
    )
    store.set_profile(username, profile_record)
    return EnrollOut(username=username, clips=len(clips))


# Verify
@router.post("/verify", status_code=200)
def verify(
    challenge_id: Annotated[str, Form(pattern=CHALLENGE_ID_PATTERN)],
    audio: UploadFile,
    store: Store,
    clock: Clock,
    settings: AppSettings,
    models: AppModels,
) -> VerifyOut:
    now = clock()
    samples = read_audio(audio, settings.max_upload_bytes, "audio")
    try:
        taken = store.take_challenge(challenge_id)
    except NotFound:
        logger.warning("Challenge= %s", challenge_id)
        raise
    enrolled_profile = store.get_profile(taken.username)
    try:
        store.begin_attempt(taken.username)
    except LockedOut:
        logger.warning(
            "Lockedout: username= %s challenge_id= %s", taken.username, challenge_id
        )
        raise
    result = verify_attempt(
        taken.challenge,
        samples=samples,
        profile=enrolled_profile.profile,
        transcriber=models.transcriber,
        embedder=models.embedder,
        now=now,
        threshold=threshold_for(enrolled_profile.clips),
    )
    store.add_attempt(
        AttemptRecord(
            now,
            taken.username,
            challenge_id,
            result.outcome,
            result.transcript,
            result.score,
            result.asr_seconds,
            result.speaker_seconds,
        )
    )
    logger.info(
        "user=%s outcome=%s arrival=%s score=%s asr=%s speaker=%s",
        taken.username,
        result.outcome,
        (now - taken.challenge.issued_at).total_seconds(),
        result.score,
        result.asr_seconds,
        result.speaker_seconds,
    )
    store.finish_attempt(taken.username, result.outcome)
    if result.outcome == Outcome.ACCEPTED:
        return VerifyOut(outcome="accepted")
    elif result.outcome == Outcome.EXPIRED:
        return VerifyOut(outcome="expired")
    else:
        return VerifyOut(outcome="rejected")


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
