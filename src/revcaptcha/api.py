import random
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse

from revcaptcha.challenge import create_challenge
from revcaptcha.memory import AlreadyExists, MemoryStore, NotFound
from revcaptcha.schemas import ChallengeCreate, ChallengeOut, UserCreate, UserOut
from revcaptcha.store import USERNAME_PATTERN

router = APIRouter()


# Alias
def get_store(request: Request) -> MemoryStore:
    return request.app.state.store


def get_clock(request: Request) -> Callable[[], datetime]:
    return request.app.state.clock


def get_rng(request: Request) -> random.Random:
    return request.app.state.rng


Store = Annotated[MemoryStore, Depends(get_store)]

Clock = Annotated[Callable[[], datetime], Depends(get_clock)]

Rng = Annotated[random.Random, Depends(get_rng)]


@dataclass(frozen=True)
class Settings:
    whisper_model: str = "small"
    campp_dir: Path = Path("models/campplus")


def utc_now():
    return datetime.now(UTC)


def create_app(settings=None, *, clock=None, rng=None) -> FastAPI:
    app = FastAPI()
    if settings is not None:
        app.state.settings = settings
    elif settings is None:
        app.state.settings = Settings()
    app.state.store = MemoryStore()

    if clock is not None:
        app.state.clock = clock
    elif clock is None:
        app.state.clock = utc_now

    if rng is not None:
        app.state.rng = rng
    elif rng is None:
        app.state.rng = secrets.SystemRandom()

    app.include_router(router)

    @app.exception_handler(NotFound)
    def not_found(request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(AlreadyExists)
    def already_exist(request: Request, exc: AlreadyExists) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    return app


@router.get("/health")
def health():
    return {"health": "ok"}


@router.post("/users", status_code=201)
def create_user(store: Store, clock: Clock, body: UserCreate) -> UserOut:
    user = store.add_user(body.username, clock())
    userout = UserOut(username=user.username, created_at=user.created_at, enrolled=False)
    return userout


@router.get("/users/{username}", status_code=200)
def get_user(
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


app = create_app()
# print([r for r in router.routes])
# print(utc_now().tzinfo)
# print(create_app(clock=lambda: 1).state.clock())
# print(create_app().state.rng)
