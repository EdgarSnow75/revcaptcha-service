import threading
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from revcaptcha.challenge import Challenge


# Custom Exceptions
class AlreadyExists(Exception):
    """Raised when an object with the same name already exists in the store/database"""


class NotFound(Exception):
    """Raised when an stored object is not found"""


class NotEnrolled(Exception):
    """Raised when a user has no profile or not enrolled"""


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


class MemoryStore:
    def __init__(self):
        self.users = {}
        self.challenges = {}
        self._lock = threading.Lock()
        self.profiles = {}

    # User Methods
    def add_user(self, username: str, now: datetime) -> UserRecord:
        with self._lock:
            if username in self.users:
                raise AlreadyExists(f"user {username} already exists")
            user = UserRecord(username, now)
            self.users[username] = user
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

    def has_profile(self, username) -> bool:
        return username in self.profiles

    def set_profile(self, username, record):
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
