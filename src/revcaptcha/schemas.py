from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from revcaptcha.store import USERNAME_PATTERN


class UserCreate(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    model_config = ConfigDict(extra="forbid")


class UserOut(BaseModel):
    username: str
    created_at: datetime
    enrolled: bool


class ChallengeCreate(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    model_config = ConfigDict(extra="forbid")


class ChallengeOut(BaseModel):
    challenge_id: str
    code: str
    expires_at: datetime
