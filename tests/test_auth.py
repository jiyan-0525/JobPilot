"""Tests for local registration and login (no network, temp SQLite DB)."""
import sqlite3

from resume_jobs.auth import authenticate, hash_password, register, verify_password


def test_hash_is_salted_and_verifies():
    first = hash_password("correct horse")
    second = hash_password("correct horse")
    assert first != second
    assert verify_password("correct horse", first)
    assert not verify_password("wrong password", first)


def test_verify_rejects_malformed_hash():
    assert not verify_password("anything", "not-a-hash")


def test_register_then_login(tmp_path):
    db = str(tmp_path / "users.db")
    ok, _ = register("alice@example.com", "secret-pass", "secret-pass", db_path=db)
    assert ok

    user = authenticate("alice@example.com", "secret-pass", db_path=db)
    assert user is not None
    assert user["email"] == "alice@example.com"
    assert "password_hash" not in user


def test_login_wrong_password_or_unknown_email(tmp_path):
    db = str(tmp_path / "users.db")
    register("alice@example.com", "secret-pass", "secret-pass", db_path=db)

    assert authenticate("alice@example.com", "nope-nope", db_path=db) is None
    assert authenticate("bob@example.com", "secret-pass", db_path=db) is None
    assert authenticate("", "", db_path=db) is None


def test_email_is_case_insensitive_and_unique(tmp_path):
    db = str(tmp_path / "users.db")
    register("Alice@Example.com", "secret-pass", "secret-pass", db_path=db)

    ok, msg = register("alice@example.com", "secret-pass", "secret-pass", db_path=db)
    assert not ok and "already exists" in msg
    assert authenticate("ALICE@example.com", "secret-pass", db_path=db) is not None


def test_register_rejects_bad_input(tmp_path):
    db = str(tmp_path / "users.db")

    assert not register("alice", "secret-pass", "secret-pass", db_path=db)[0]
    assert not register("alice@", "secret-pass", "secret-pass", db_path=db)[0]
    assert not register("alice@example.com", "short", "short", db_path=db)[0]
    assert not register("alice@example.com", "secret-pass", "different", db_path=db)[0]


def test_password_is_not_stored_in_plaintext(tmp_path):
    db = str(tmp_path / "users.db")
    register("alice@example.com", "secret-pass", "secret-pass", db_path=db)

    conn = sqlite3.connect(db)
    stored = conn.execute("SELECT password_hash FROM users").fetchone()[0]
    conn.close()
    assert "secret-pass" not in stored


def test_legacy_username_table_is_migrated(tmp_path):
    db = str(tmp_path / "users.db")
    conn = sqlite3.connect(db)
    conn.execute(
        """CREATE TABLE users (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               username TEXT NOT NULL UNIQUE COLLATE NOCASE,
               password_hash TEXT NOT NULL,
               created_at TEXT NOT NULL
           )"""
    )
    conn.execute(
        "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
        ("legacy", hash_password("secret-pass"), "2026-01-01T00:00:00+00:00"),
    )
    conn.commit()
    conn.close()

    assert authenticate("legacy", "secret-pass", db_path=db) is not None
    assert register("new@example.com", "secret-pass", "secret-pass", db_path=db)[0]
    assert authenticate("new@example.com", "secret-pass", db_path=db) is not None
