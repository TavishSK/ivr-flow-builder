from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

PASSWORD_ITERATIONS = 310_000


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _b64decode(value: str) -> bytes:
    padded = value + "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(padded)


def hash_password(password: str) -> str:
    """Create a salted PBKDF2-SHA256 password hash."""

    if not password:
        raise ValueError("Password cannot be empty.")

    salt = secrets.token_bytes(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        PASSWORD_ITERATIONS,
    )

    return (
        f"pbkdf2_sha256${PASSWORD_ITERATIONS}"
        f"${_b64encode(salt)}"
        f"${_b64encode(digest)}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a stored password hash."""

    try:
        algorithm, iterations_text, salt_text, digest_text = (
            stored_hash.split("$")
        )

        if algorithm != "pbkdf2_sha256":
            return False

        iterations = int(iterations_text)

        if iterations < 100_000 or iterations > 2_000_000:
            return False

        salt = _b64decode(salt_text)
        expected = _b64decode(digest_text)

        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt,
            iterations,
        )

        return hmac.compare_digest(actual, expected)

    except (ValueError, TypeError):
        return False


def create_access_token(
    subject: str,
    secret: str,
    expires_seconds: int = 3600,
) -> str:
    """Create a signed HS256 JWT access token."""

    now = int(time.time())

    header = {
        "alg": "HS256",
        "typ": "JWT",
    }

    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + expires_seconds,
    }

    encoded_header = _b64encode(
        json.dumps(header, separators=(",", ":")).encode()
    )

    encoded_payload = _b64encode(
        json.dumps(payload, separators=(",", ":")).encode()
    )

    signing_input = f"{encoded_header}.{encoded_payload}"

    signature = hmac.new(
        secret.encode(),
        signing_input.encode(),
        hashlib.sha256,
    ).digest()

    return f"{signing_input}.{_b64encode(signature)}"


def decode_access_token(
    token: str,
    secret: str,
) -> dict[str, Any]:
    """Verify the JWT signature and expiration."""

    try:
        parts = token.split(".")

        if len(parts) != 3:
            raise ValueError("Malformed token.")

        encoded_header, encoded_payload, encoded_signature = parts

        header = json.loads(_b64decode(encoded_header))
        payload = json.loads(_b64decode(encoded_payload))

        if not isinstance(header, dict) or not isinstance(payload, dict):
            raise TypeError("Invalid token structure.")

        if header.get("alg") != "HS256" or header.get("typ") != "JWT":
            raise ValueError("Unsupported token algorithm.")

        signing_input = f"{encoded_header}.{encoded_payload}"

        expected_signature = hmac.new(
            secret.encode(),
            signing_input.encode(),
            hashlib.sha256,
        ).digest()

        supplied_signature = _b64decode(encoded_signature)

        if not hmac.compare_digest(
            expected_signature,
            supplied_signature,
        ):
            raise ValueError("Invalid token signature.")

        subject = payload.get("sub")
        issued_at = payload.get("iat")
        expires_at = payload.get("exp")

        if not isinstance(subject, str) or not subject:
            raise ValueError("Invalid token subject.")

        if (
            isinstance(issued_at, bool)
            or not isinstance(issued_at, int)
            or isinstance(expires_at, bool)
            or not isinstance(expires_at, int)
        ):
            raise TypeError("Invalid token timestamps.")

        now = int(time.time())

        if issued_at > now + 30:
            raise ValueError("Token issued in the future.")

        if expires_at <= now or expires_at <= issued_at:
            raise ValueError("Token expired or invalid.")

        return payload

    except (
        ValueError,
        TypeError,
        KeyError,
        json.JSONDecodeError,
    ) as error:
        raise ValueError("Invalid or expired access token.") from error
