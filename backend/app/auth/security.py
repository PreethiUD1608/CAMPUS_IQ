import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from app.config import get_required_env


_PASSWORD_ITERATIONS = 600_000
_PASSWORD_ALGORITHM = "pbkdf2_sha256"
_TOKEN_LIFETIME = timedelta(hours=1)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS
    )
    return (
        f"{_PASSWORD_ALGORITHM}${_PASSWORD_ITERATIONS}"
        f"${salt.hex()}${digest.hex()}"
    )


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = password_hash.split("$")
        if (
            algorithm != _PASSWORD_ALGORITHM
            or int(iterations) != _PASSWORD_ITERATIONS
        ):
            return False
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            _PASSWORD_ITERATIONS,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def create_access_token(user_id: int) -> str:
    expires_at = datetime.now(timezone.utc) + _TOKEN_LIFETIME
    return jwt.encode(
        {"sub": str(user_id), "exp": expires_at},
        get_required_env("JWT_SECRET"),
        algorithm="HS256",
    )


def decode_access_token(token: str) -> int:
    payload = jwt.decode(
        token,
        get_required_env("JWT_SECRET"),
        algorithms=["HS256"],
    )
    return int(payload["sub"])
