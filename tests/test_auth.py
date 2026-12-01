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
    ok, _ = register("alice", "secret-pass", "secret-pass", db_path=db)
    assert ok

    user = authenticate("alice", "secret-pass", db_path=db)
    assert user is not None
    assert user["username"] == "alice"
    assert "password_hash" not in user


def test_login_wrong_password_or_unknown_user(tmp_path):
    db = str(tmp_path / "users.db")
    register("alice", "secret-pass", "secret-pass", db_path=db)

    assert authenticate("alice", "nope-nope", db_path=db) is None
    assert authenticate("bob", "secret-pass", db_path=db) is None
    assert authenticate("", "", db_path=db) is None


def test_username_is_case_insensitive(tmp_path):
    db = str(tmp_path / "users.db")
    register("Alice", "secret-pass", "secret-pass", db_path=db)

    ok, msg = register("alice", "secret-pass", "secret-pass", db_path=db)
    assert not ok and "taken" in msg
    assert authenticate("ALICE", "secret-pass", db_path=db) is not None


def test_register_rejects_bad_input(tmp_path):
    db = str(tmp_path / "users.db")

    assert not register("ab", "secret-pass", "secret-pass", db_path=db)[0]
    assert not register("bad name!", "secret-pass", "secret-pass", db_path=db)[0]
    assert not register("alice", "short", "short", db_path=db)[0]
    assert not register("alice", "secret-pass", "different", db_path=db)[0]


def test_password_is_not_stored_in_plaintext(tmp_path):
    db = str(tmp_path / "users.db")
    register("alice", "secret-pass", "secret-pass", db_path=db)

    conn = sqlite3.connect(db)
    stored = conn.execute("SELECT password_hash FROM users").fetchone()[0]
    conn.close()
    assert "secret-pass" not in stored
