"""Field-level encryption (AES-256-GCM) and keyed blind indexes (HMAC-SHA256).

Sensitive identifiers (national ID, device serial number) are stored encrypted.
Exact-match lookup and uniqueness use a separate HMAC "blind index" so the
plaintext never needs to be stored or compared in the database.
"""

import base64
import hashlib
import hmac
import os
import re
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


_AR_DIACRITICS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه",
                          "ؤ": "و", "ئ": "ي"})
_SPLIT = re.compile(r"[\s\-'’.,]+")


def normalize_name_token(word: str) -> str:
    """Fold case, accents and Arabic diacritics/letter variants so equivalent spellings match."""
    w = unicodedata.normalize("NFKC", word).strip().casefold()
    w = _AR_DIACRITICS.sub("", w).translate(_AR_FOLD)
    decomposed = unicodedata.normalize("NFKD", w)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def name_tokens(*names: str | None) -> set[str]:
    """Normalised whole words of the given names (empty words dropped)."""
    out: set[str] = set()
    for name in names:
        if name:
            out.update(t for t in (normalize_name_token(p) for p in _SPLIT.split(name)) if t)
    return out


def name_token_index(token: str, *, hospital_id: str) -> str:
    """Blind index of a normalised name token, scoped per hospital to limit cross-tenant linkage."""
    msg = f"patients.name_token:{hospital_id}:{token}".encode()
    return hmac.new(_key("blind_index_key"), msg, hashlib.sha256).hexdigest()
