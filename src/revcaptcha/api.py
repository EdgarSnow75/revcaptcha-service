import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI

from revcaptcha.memory import MemoryStore

router = APIRouter()


@dataclass(frozen=True)
class Setting:
    whisper_model: str = "small"
    campp_dir: Path = Path("models/campplus")


def utc_now():
    return datetime.now(UTC)


def create_app(settings=None, *, clock=None, rng=None) -> FastAPI:
    app = FastAPI()
    if settings is not None:
        app.state.settings = settings
    elif settings is None:
        app.state.settings = Setting()
    app.state.store = MemoryStore()

    if clock is not None:
        app.state.clock = clock
    elif clock is None:
        app.state.clock = utc_now()

    if rng is not None:
        app.state.rng = rng
    elif rng is None:
        app.state.rng = secrets.SystemRandom()

    app.include_router(router)
    return app


@router.get("/health")
def health():
    return {"health": "ok"}


app = create_app()
# print([r for r in router.routes])
# print(utc_now().tzinfo)
# print(create_app(clock=lambda: 1).state.clock())
# print(create_app().state.rng)
