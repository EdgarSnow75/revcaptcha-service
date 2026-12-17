from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from revcaptcha.store import USERNAME_PATTERN


# Users
class UserCreate(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    model_config = ConfigDict(extra="forbid")


class UserOut(BaseModel):
    username: str
    created_at: datetime
    enrolled: bool


# Challenges
class ChallengeCreate(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    model_config = ConfigDict(extra="forbid")


class ChallengeOut(BaseModel):
    challenge_id: str
    code: str
    expires_at: datetime


# Enroll
class EnrollOut(BaseModel):
    username: str
    clips: int


# Verify
class VerifyOut(BaseModel):
    outcome: Literal["accepted", "expired", "rejected"]
