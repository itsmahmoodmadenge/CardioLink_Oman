"""Field-level encryption (AES-256-GCM) and keyed blind indexes (HMAC-SHA256).

Sensitive identifiers (national ID, device serial number) are stored encrypted.
Exact-match lookup and uniqueness use a separate HMAC "blind index" so the
plaintext never needs to be stored or compared in the database.
"""

import base64
import hashlib
import hmac
import os
import unicodedata

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

_VERSION = b"\x01"


def _key(name: str) -> bytes:
    settings = get_settings()
    raw = getattr(settings, name).get_secret_value()
    key = base64.urlsafe_b64decode(raw)
    if len(key) != 32:
        raise RuntimeError(f"{name} must decode to 32 bytes")
    return key


def normalize_identifier(value: str) -> str:
    """Canonical form for identifiers: NFKC, trimmed, upper-case, no spaces or dashes."""
    v = unicodedata.normalize("NFKC", value).strip().upper()
    return "".join(ch for ch in v if ch not in " -")


def encrypt(plaintext: str, *, context: str) -> bytes:
    """Encrypt; `context` is bound as associated data (e.g. 'patients.national_id')."""
    nonce = os.urandom(12)
    ct = AESGCM(_key("field_encryption_key")).encrypt(nonce, plaintext.encode(), context.encode())
    return _VERSION + nonce + ct


def decrypt(token: bytes, *, context: str) -> str:
    if not token or token[:1] != _VERSION:
        raise ValueError("Unsupported ciphertext version")
    nonce, ct = token[1:13], token[13:]
    return AESGCM(_key("field_encryption_key")).decrypt(nonce, ct, context.encode()).decode()


def blind_index(value: str, *, context: str) -> str:
    msg = f"{context}:{normalize_identifier(value)}".encode()
    return hmac.new(_key("blind_index_key"), msg, hashlib.sha256).hexdigest()


def mask(value: str, visible: int = 4) -> str:
    return "*" * max(len(value) - visible, 0) + value[-visible:]
