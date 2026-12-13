import random
from datetime import UTC, datetime

import pytest

from revcaptcha.challenge import create_challenge
from revcaptcha.memory import AlreadyExists, MemoryStore, NotFound

T0 = datetime(2026, 12, 10, 0, tzinfo=UTC)


def test_add_then_get():
    store = MemoryStore()
    store.add_user("edgar", T0)
    user = store.get_user("edgar")
    assert user.username == "edgar"
    assert user.created_at == T0


def test_add_twice():
    store = MemoryStore()
    store.add_user("edgar", T0)
    with pytest.raises(AlreadyExists, match="user edgar already exists"):
        store.add_user("edgar", T0)


def test_get_unknown():
    store = MemoryStore()
    store.add_user("edgar", T0)
    with pytest.raises(NotFound, match="user nobody not found"):
        store.get_user("nobody")


def test_add_challenge():
    store = MemoryStore()
    challenge = create_challenge(random.Random(7), T0)
    store.add_challenge(challenge, "edgar")
    assert store.challenges[challenge.id].username == "edgar"
