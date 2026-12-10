import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse

from revcaptcha.memory import AlreadyExists, MemoryStore, NotFound
from revcaptcha.schemas import UserCreate, UserOut
from revcaptcha.store import USERNAME_PATTERN

router = APIRouter()


def get_store(request: Request) -> MemoryStore:
    return request.app.state.store


def get_clock(reqeust: Request) -> Callable[[], datetime]:
    return reqeust.app.state.clock


store_dep = Annotated[MemoryStore, Depends(get_store)]

clock_dep = Annotated[Callable[[], datetime], Depends(get_clock)]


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
    def already_exits(request: Request, exc: AlreadyExists) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    return app


@router.get("/health")
def health():
    return {"health": "ok"}


@router.post("/users", status_code=201)
def create_user(store: store_dep, clock: clock_dep, body: UserCreate) -> UserOut:
    user = store.add_user(body.username, clock())
    userout = UserOut(username=user.username, created_at=user.created_at, enrolled=False)
    return userout


@router.get("/users/{username}", status_code=200)
def get_user(
    username: Annotated[str, PathParam(pattern=USERNAME_PATTERN)], store: store_dep
) -> UserOut:
    user = store.get_user(username=username)
    userout = UserOut(username=user.username, created_at=user.created_at, enrolled=False)
    return userout


app = create_app()
# print([r for r in router.routes])
# print(utc_now().tzinfo)
# print(create_app(clock=lambda: 1).state.clock())
# print(create_app().state.rng)
