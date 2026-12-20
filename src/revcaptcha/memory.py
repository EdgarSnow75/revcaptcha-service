import threading
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from revcaptcha.challenge import Challenge
from revcaptcha.verify import Outcome


# Custom Exceptions
class AlreadyExists(Exception):
    """Raised when an object with the same name already exists in the store/database"""


class NotFound(Exception):
    """Raised when an stored object is not found"""


class NotEnrolled(Exception):
    """Raised when a user has no profile or not enrolled"""


class LockedOut(Exception):
    """Raised when a user has exceeded their current retry limit"""


# Frozen Dataclasses
@dataclass(frozen=True)
class UserRecord:
    username: str
    created_at: datetime


@dataclass(frozen=True)
class ChallengeRecord:
    challenge: Challenge
    username: str


@dataclass(frozen=True)
class ProfileRecord:
    profile: np.ndarray
    model: str
    clips: int
    created_at: datetime


@dataclass(frozen=True)
class AttemptRecord:
    at: datetime
    username: str
    challenge_id: str
    outcome: Outcome
    transcript: str | None
    score: float | None
    asr_seconds: float | None
    speaker_seconds: float | None


class MemoryStore:
    def __init__(self, *, max_failures=3):
        self.users = {}
        self.challenges = {}
        self._lock = threading.Lock()
        self.profiles = {}
        self.attempts = []
        self.max_failures = max_failures
        self.failures = {}

    # User Methods
    def add_user(self, username: str, now: datetime) -> UserRecord:
        with self._lock:
            if username in self.users:
                raise AlreadyExists(f"user {username} already exists")
            user = UserRecord(username, now)
            self.users[username] = user
            self.failures[username] = 0
        return user

    def get_user(self, username) -> UserRecord:
        try:
            user = self.users[username]
            return user
        except KeyError:
            raise NotFound(f"user {username} not found") from None

    # Challenge Methods
    def add_challenge(self, challenge, username) -> None:
        self.challenges[challenge.id] = ChallengeRecord(challenge, username)

    def take_challenge(self, challenge_id) -> ChallengeRecord:
        with self._lock:
            result = self.challenges.pop(challenge_id, None)
            if result is None:
                raise NotFound("unknown or already used challenge")
            return result

    # Profile
    def has_profile(self, username) -> bool:
        return username in self.profiles

    def set_profile(self, username, record) -> None:
        with self._lock:
            if self.has_profile(username):
                raise AlreadyExists(f"user {username} already enrolled")
            else:
                self.profiles[username] = record

    def get_profile(self, username) -> ProfileRecord:
        try:
            return self.profiles[username]
        except KeyError:
            raise NotEnrolled(f"user {username} not enrolled yet") from None

    # Attempt
    def add_attempt(self, record) -> None:
        with self._lock:
            self.attempts.append(record)

    def begin_attempt(self, username):
        with self._lock:
            count = self.failures.get(username, 0)
            if count >= self.max_failures:
                raise LockedOut(f"user {username} has exceeded their retry limit")
            self.failures[username] = count + 1

    def finish_attempt(self, username, outcome):
        with self._lock:
            if outcome == Outcome.ACCEPTED:
                self.failures[username] = 0
            elif outcome == Outcome.EXPIRED:
                count = self.failures.get(username, 0)
                self.failures[username] = max(0, count - 1)

    # Locked
    def is_locked_out(self, username) -> bool:
        return self.failures.get(username, 0) >= self.max_failures
