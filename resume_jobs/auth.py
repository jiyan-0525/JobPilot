"""Local user accounts: registration and login backed by SQLAlchemy (SQLite).

Passwords are hashed with PBKDF2-HMAC-SHA256 and a per-user random salt; only
the hash is stored.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import String, create_engine, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "users.db")
PBKDF2_ITERATIONS = 310_000
MIN_PASSWORD_LENGTH = 8
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255, collation="NOCASE"), unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[str]


_engines: dict[str, Engine] = {}


def _engine(db_path: str) -> Engine:
    if db_path not in _engines:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        engine = create_engine(f"sqlite:///{os.path.abspath(db_path)}")
        _migrate_legacy_username(engine)
        Base.metadata.create_all(engine)
        _engines[db_path] = engine
    return _engines[db_path]


def _migrate_legacy_username(engine: Engine) -> None:
    """Accounts created before the email switch keep their login name as their email."""
    inspector = inspect(engine)
    if not inspector.has_table("users"):
        return
    if "username" not in {c["name"] for c in inspector.get_columns("users")}:
        return
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE users RENAME TO users_legacy")
        Base.metadata.create_all(conn)
        conn.exec_driver_sql(
            "INSERT INTO users (id, email, password_hash, created_at) "
            "SELECT id, username, password_hash, created_at FROM users_legacy"
        )
        conn.exec_driver_sql("DROP TABLE users_legacy")


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
    )
    return hmac.compare_digest(digest.hex(), digest_hex)


def register(email: str, password: str, confirm: str, db_path: str = DB_PATH) -> tuple[bool, str]:
    """Create an account keyed by email. Returns (ok, message)."""
    email = (email or "").strip()
    if not EMAIL_RE.match(email):
        return False, "Please enter a valid email address."
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if password != confirm:
        return False, "Passwords do not match."

    with Session(_engine(db_path)) as session:
        session.add(User(
            email=email,
            password_hash=hash_password(password),
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return False, "An account with this email already exists."
    return True, "Account created. You can log in now."


def authenticate(email: str, password: str, db_path: str = DB_PATH) -> dict | None:
    """Return the user's public record if the credentials are valid, else None."""
    email = (email or "").strip()
    if not email or not password:
        return None
    with Session(_engine(db_path)) as session:
        user = session.scalar(select(User).where(User.email == email))
        if user is None or not verify_password(password, user.password_hash):
            return None
        return {"id": user.id, "email": user.email}
