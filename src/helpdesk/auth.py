"""Secure authentication primitives (standard library only).

Copyright (c) 2026 Faris Ali Javed. MIT licence — see LICENSE.

Passwords are never stored or logged. They are hashed with
PBKDF2-HMAC-SHA256, a unique random salt per password, and verified
with a constant-time comparison.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets

PBKDF2_ITERATIONS = 600_000  # OWASP-recommended order of magnitude for SHA-256
_SALT_BYTES = 16
_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        PBKDF2_ITERATIONS,
        base64.b64encode(salt).decode(),
        base64.b64encode(digest).decode(),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt, int(iterations)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# Verified against when an email is unknown, so login timing does not
# reveal whether an account exists.
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Sessions/CSRF tokens are stored only as SHA-256 hashes."""
    return hashlib.sha256(token.encode()).hexdigest()


def tokens_match(presented: str | None, stored_hash: str | None) -> bool:
    if not presented or not stored_hash:
        return False
    return hmac.compare_digest(token_hash(presented), stored_hash)


def normalise_email(email: str) -> str:
    return email.strip().lower()


_PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")  # E.164, e.g. +447435692674


def normalise_phone(phone: str) -> str:
    return re.sub(r"[\s\-()]", "", phone.strip())


def validate_phone(phone: str) -> list[str]:
    if not phone.strip():
        return []  # phone is optional; SMS only sent when present
    if not _PHONE_RE.match(normalise_phone(phone)):
        return ["Phone must be international format, e.g. +447435692674."]
    return []


def validate_signup(name: str, email: str, password: str, phone: str = "") -> list[str]:
    errors: list[str] = []
    if not 2 <= len(name.strip()) <= 80:
        errors.append("Name must be 2-80 characters.")
    if len(email) > 254 or not _EMAIL_RE.match(normalise_email(email)):
        errors.append("Enter a valid email address.")
    errors.extend(validate_phone(phone))
    errors.extend(validate_password(password))
    return errors


def validate_password(password: str) -> list[str]:
    errors: list[str] = []
    if not 10 <= len(password) <= 128:
        errors.append("Password must be 10-128 characters.")
    if not any(c.islower() for c in password):
        errors.append("Password needs a lowercase letter.")
    if not any(c.isupper() for c in password):
        errors.append("Password needs an uppercase letter.")
    if not any(c.isdigit() for c in password):
        errors.append("Password needs a number.")
    return errors
