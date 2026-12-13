import threading
from dataclasses import dataclass
from datetime import datetime

from revcaptcha.challenge import Challenge


class NotFound(Exception):
    """Raised when an stored object is not found"""


class AlreadyExists(Exception):
    """Raised when an object with the same name already exists in the store/database"""


@dataclass(frozen=True)
class UserRecord:
    username: str
    created_at: datetime


@dataclass(frozen=True)
class ChallengeRecord:
    challenge: Challenge
    username: str


class MemoryStore:
    def __init__(self):
        self.users = {}
        self.challenges = {}
        self._lock = threading.Lock()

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
