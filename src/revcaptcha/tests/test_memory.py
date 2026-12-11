import random
from datetime import UTC, datetime

import pytest

from revcaptcha.challenge import create_challenge
from revcaptcha.memory import AlreadyExists, MemoryStore, NotFound

T0 = datetime(2026, 12, 10, 0, tzinfo=UTC)


def test_create_user():
    store = MemoryStore()
    store.add_user("edgar", T0)
    user = store.get_user("edgar")
    assert user.username == "edgar"
    assert user.created_at == T0


def test_add_error():
    store = MemoryStore()
    store.add_user("edgar", T0)
    with pytest.raises(AlreadyExists):
        store.add_user("edgar", T0)


def test_find_error():
    store = MemoryStore()
    store.add_user("edgar", T0)
    with pytest.raises(NotFound):
        store.get_user("edgar!")


def test_add_challenge():
    store = MemoryStore()
    challenge = create_challenge(random.Random(7), T0)
    store.add_challenge(challenge, "edgar")
    assert store.challenges[challenge.id].username == "edgar"
