"""Authentication, signed sessions, and role checks for the dashboard."""

from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from typing import Any

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


ROLES = ("ADMIN", "VIEWER")
SESSION_KEY = "auth_token"
HASH_ITERATIONS = 600_000
SESSION_DURATION_SECONDS = 8 * 60 * 60


def setting(name: str, default: str | None = None) -> str | None:
    """Read a setting from the environment first, then Streamlit secrets."""
    value = os.getenv(name)
    if value is not None:
        return value
    try:
        secret = st.secrets[name]
    except (KeyError, StreamlitSecretNotFoundError):
        return default
    return str(secret)


def hash_password(password: str, iterations: int = HASH_ITERATIONS) -> str:
    """Create a salted PBKDF2 hash suitable for configuration."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    encode = lambda value: base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")
    return f"pbkdf2_sha256${iterations}${encode(salt)}${encode(digest)}"


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, iteration_text, salt_text, expected_text = encoded_hash.split("$")
        iterations = int(iteration_text)
        if algorithm != "pbkdf2_sha256" or not 100_000 <= iterations <= 2_000_000:
            return False
        decode = lambda value: base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        salt = decode(salt_text)
        expected = decode(expected_text)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def _configured_users() -> list[tuple[str, str, str]]:
    users = []
    for role in ROLES:
        username = setting(f"{role}_USERNAME")
        password_hash = setting(f"{role}_PASSWORD_HASH")
        if username and password_hash:
            users.append((role, username, password_hash))
    return users


def _valid_password_hash(encoded_hash: str) -> bool:
    try:
        algorithm, iteration_text, salt_text, digest_text = encoded_hash.split("$")
        iterations = int(iteration_text)
        decode = lambda value: base64.urlsafe_b64decode(
            value + "=" * (-len(value) % 4)
        )
        return (
            algorithm == "pbkdf2_sha256"
            and 100_000 <= iterations <= 2_000_000
            and len(decode(salt_text)) >= 16
            and len(decode(digest_text)) == hashlib.sha256().digest_size
        )
    except (ValueError, TypeError):
        return False


def configuration_ready() -> bool:
    secret = setting("AUTH_SECRET")
    username = setting("ADMIN_USERNAME")
    password_hash = setting("ADMIN_PASSWORD_HASH")
    return (
        secret is not None
        and len(secret) >= 32
        and bool(username)
        and password_hash is not None
        and _valid_password_hash(password_hash)
    )


def _signing_key() -> bytes:
    secret = setting("AUTH_SECRET")
    if not secret:
        raise RuntimeError("AUTH_SECRET belum dikonfigurasi.")
    return secret.encode("utf-8")


def _encode_token(payload: dict[str, Any]) -> str:
    body = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).decode("ascii").rstrip("=")
    signature = hmac.new(_signing_key(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def _decode_token(token: str) -> dict[str, Any] | None:
    try:
        body, signature = token.rsplit(".", 1)
        expected = hmac.new(_signing_key(), body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(
            base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8")
        )
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError, RuntimeError):
        return None
    if (
        not isinstance(payload, dict)
        or payload.get("role") not in ROLES
        or not isinstance(payload.get("username"), str)
        or not isinstance(payload.get("expires_at"), int)
        or payload["expires_at"] <= int(time.time())
    ):
        return None
    return payload


def login(username: str, password: str) -> bool:
    for role, configured_username, password_hash in _configured_users():
        if role == "ADMIN" and hmac.compare_digest(
            username, configured_username
        ) and verify_password(password, password_hash):
            now = int(time.time())
            st.session_state[SESSION_KEY] = _encode_token(
                {
                    "username": configured_username,
                    "role": role,
                    "expires_at": now + SESSION_DURATION_SECONDS,
                }
            )
            return True
    return False


def current_user() -> dict[str, str]:
    token = st.session_state.get(SESSION_KEY)
    if not isinstance(token, str):
        return {"username": "Pengunjung", "role": "VIEWER"}
    payload = _decode_token(token)
    if payload is None:
        st.session_state.pop(SESSION_KEY, None)
        return {"username": "Pengunjung", "role": "VIEWER"}
    return {"username": payload["username"], "role": payload["role"]}


def require_role(*allowed_roles: str) -> dict[str, str]:
    user = current_user()
    if user["role"] not in allowed_roles:
        raise PermissionError("Anda tidak memiliki izin untuk melakukan tindakan ini.")
    return user


def logout() -> None:
    st.session_state.clear()


if __name__ == "__main__":
    if sys.argv[1:] != ["hash-password"]:
        raise SystemExit("Gunakan: python auth.py hash-password")
    password = getpass.getpass("Password baru: ")
    if len(password) < 12:
        raise SystemExit("Gunakan password minimal 12 karakter.")
    print(hash_password(password))
