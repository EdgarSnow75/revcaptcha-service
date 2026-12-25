from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    Engine,
    ForeignKey,
    Identity,
    Integer,
    Text,
    create_engine,
)
from sqlalchemy.dialects.postgresql import ARRAY, REAL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from revcaptcha.scoring import THRESHOLDS
from revcaptcha.store import USERNAME_PATTERN


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    username: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint(f"username ~ '{USERNAME_PATTERN}'", name="username_pattern"),
    )


threshold_unpacked = ", ".join(str(n) for n in sorted(THRESHOLDS))


class ProfileRow(Base):
    __tablename__ = "voice_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    model: Mapped[str] = mapped_column(Text)
    clips: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint(f"clips IN ({threshold_unpacked})", name="clips_allowed"),
    )


class ChallengeRow(Base):
    __tablename__ = "challenges"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        index=True,
    )
    code: Mapped[str] = mapped_column(Text)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint(
            r"code ~ '^[A-NP-Z0-9]{5}$' AND code !~ '(.)\1' AND code !~ '[0-9]{2}'",
            name="code_format",
        ),
        CheckConstraint("expires_at > issued_at", name="expires_after_issue"),
    )


class AttemptRow(Base):
    __tablename__ = "attempts"
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    challenge_id: Mapped[str] = mapped_column(
        Text, ForeignKey("challenges.id"), unique=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(Text)
    transcript: Mapped[str | None] = mapped_column(Text)
    score: Mapped[float | None] = mapped_column(Double)
    asr_seconds: Mapped[float | None] = mapped_column(Double)
    speaker_seconds: Mapped[float | None] = mapped_column(Double)
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('accepted', 'expired', 'gate_rejected', 'speaker_rejected')",
            name="outcome_values",
        ),
    )


def make_engine(url: str) -> Engine:
    return create_engine(url, connect_args={"options": "-c timezone=utc"})
