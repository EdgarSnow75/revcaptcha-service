import random
from datetime import UTC, datetime

import numpy as np
import pytest

from revcaptcha.challenge import create_challenge
from revcaptcha.memory import (
    AlreadyExists,
    LockedOut,
    MemoryStore,
    NotEnrolled,
    NotFound,
    ProfileRecord,
)
from revcaptcha.verify import Outcome

T0 = datetime(2026, 12, 10, 0, tzinfo=UTC)


# User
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


# Challenges
def test_add_challenge():
    store = MemoryStore()
    challenge = create_challenge(random.Random(7), T0)
    store.add_challenge(challenge, "edgar")
    challenge_record = store.take_challenge(challenge.id)
    assert challenge_record.username == "edgar"
    with pytest.raises(NotFound, match="unknown or already used challenge"):
        store.take_challenge(challenge.id)


# Profile
def test_set_profile():
    store = MemoryStore()
    store.set_profile("edgar", ProfileRecord(np.array([0.6, 0.8]), "m", 5, T0))
    assert store.has_profile("edgar")
    record = store.get_profile("edgar")
    assert np.allclose(record.profile, (0.6, 0.8))
    assert record.model == "m"
    assert record.clips == 5
    assert record.created_at == T0


def test_set_twice():
    store = MemoryStore()
    store.set_profile("edgar", ProfileRecord(np.array([0.6, 0.8]), "m", 5, T0))
    with pytest.raises(AlreadyExists, match="user edgar already enrolled"):
        store.set_profile("edgar", ProfileRecord(np.array([0.6, 0.8]), "m", 5, T0))


def test_get_profile_nobody():
    store = MemoryStore()
    with pytest.raises(NotEnrolled, match="user nobody not enrolled yet"):
        store.get_profile("nobody")


# Attempt
def test_locked_out():
    store = MemoryStore()
    store.add_user("edgar", T0)
    store.begin_attempt("edgar")
    store.begin_attempt("edgar")
    store.begin_attempt("edgar")
    with pytest.raises(LockedOut, match="user edgar has exceeded their retry limit"):
        store.begin_attempt("edgar")


def test_finish_attempt():
    store = MemoryStore()
    store.add_user("second", T0)
    store.begin_attempt("second")
    store.begin_attempt("second")
    store.finish_attempt("second", Outcome.ACCEPTED)
    store.finish_attempt("second", Outcome.EXPIRED)
    assert store.failures["second"] == 0
    store.begin_attempt("second")
    store.begin_attempt("second")
    store.begin_attempt("second")
    with pytest.raises(LockedOut, match="user second has exceeded their retry limit"):
        store.begin_attempt("second")
