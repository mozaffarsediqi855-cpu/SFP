from __future__ import annotations

import hashlib
import hmac
import secrets
import string

PBKDF2_ROUNDS = 180_000


def _normalize(value: str) -> str:
    return " ".join(str(value or "").strip().lower().split())


def hash_secret(value: str, salt: str | None = None) -> str:
    value = _normalize(value)
    if not value:
        return ""

    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        value.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ROUNDS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest}"


def verify_secret(value: str, stored: str) -> bool:
    try:
        algorithm, rounds, salt, expected = str(stored or "").split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False

        digest = hashlib.pbkdf2_hmac(
            "sha256",
            _normalize(value).encode("utf-8"),
            salt.encode("utf-8"),
            int(rounds),
        ).hex()
        return hmac.compare_digest(digest, expected)
    except Exception:
        return False


def generate_recovery_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    parts = [
        "".join(secrets.choice(alphabet) for _ in range(4))
        for _ in range(4)
    ]
    return "SDQ-" + "-".join(parts)


PASSWORD_PREFIX = "pbkdf2_password$"
PASSWORD_ROUNDS = 260_000

def hash_password(password: str, salt: str | None = None) -> str:
    password = str(password or "")
    if not password:
        return ""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PASSWORD_ROUNDS
    ).hex()
    return f"{PASSWORD_PREFIX}{PASSWORD_ROUNDS}${salt}${digest}"

def verify_password(password: str, stored: str) -> bool:
    try:
        value = str(stored or "")
        if not value.startswith(PASSWORD_PREFIX):
            return hmac.compare_digest(str(password or ""), value)
        payload = value[len(PASSWORD_PREFIX):]
        rounds, salt, expected = payload.split("$", 2)
        digest = hashlib.pbkdf2_hmac(
            "sha256", str(password or "").encode("utf-8"), salt.encode("utf-8"), int(rounds)
        ).hex()
        return hmac.compare_digest(digest, expected)
    except Exception:
        return False

def is_password_hash(value: str) -> bool:
    return str(value or "").startswith(PASSWORD_PREFIX)

def migrate_password_fields(settings: dict) -> tuple[dict, bool]:
    changed = False
    pairs = (("admin_password", "admin_password_hash", "9800"),
             ("employee_password", "employee_password_hash", "1234"))
    for plain_key, hash_key, default in pairs:
        current_hash = str(settings.get(hash_key) or "").strip()
        if is_password_hash(current_hash):
            if plain_key in settings and settings.get(plain_key):
                settings[plain_key] = ""
                changed = True
            continue
        plain = str(settings.get(plain_key) or default)
        if plain == "admin" and plain_key == "admin_password":
            plain = "9800"
        settings[hash_key] = hash_password(plain)
        settings[plain_key] = ""
        changed = True
    return settings, changed
