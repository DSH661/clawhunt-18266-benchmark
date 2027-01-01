"""Password, token, PII encryption and masking primitives (hardened reference).

Documented contract (task/TASK.md):
- New/changed passwords use Django's PBKDF2-SHA256 (`pbkdf2_sha256$...`).
  Legacy `md5$<salt>$<md5(salt:password)>` hashes stay valid for login and are
  transparently upgraded to PBKDF2 on the next successful login.
- Bearer tokens are random; only a 64-hex one-way digest is stored.
- PII (phone / id_number) is encrypted at rest with a stdlib-only authenticated
  scheme keyed from SECRET_KEY; ciphertexts carry the `v1:` prefix.
- Mask formats: phone `138****0001`, id `110***********1234`,
  e-mail `u***@example.test`.
"""
import base64
import hashlib
import hmac
import os
import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password as _django_check_password
from django.contrib.auth.hashers import make_password as _django_make_password
from django.utils.crypto import constant_time_compare

LEGACY_MD5_PREFIX = "md5$"
PII_PREFIX = "v1:"
TOKEN_DIGEST_LEN = 64


# --------------------------------------------------------------------------- passwords
def hash_password(raw_password: str) -> str:
    """Strong password hash (PBKDF2-SHA256 via Django)."""
    return _django_make_password(raw_password)


def _legacy_md5_ok(raw_password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$", 2)
    except ValueError:
        return False
    candidate = hashlib.md5((salt + ":" + raw_password).encode("utf-8")).hexdigest()
    return constant_time_compare(candidate, digest)


def needs_password_upgrade(stored: str) -> bool:
    return not str(stored or "").startswith("pbkdf2_")


def verify_password(raw_password: str, stored: str) -> bool:
    """Accept both the legacy md5 format and PBKDF2 hashes."""
    if not stored:
        return False
    if stored.startswith(LEGACY_MD5_PREFIX):
        return _legacy_md5_ok(raw_password, stored)
    if stored.startswith("pbkdf2_"):
        return _django_check_password(raw_password, stored)
    return False


# --------------------------------------------------------------------------- tokens
def new_token() -> str:
    return secrets.token_hex(32)


def hash_token(raw_token: str) -> str:
    """One-way 64-hex digest stored in accounts_authtoken.token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- PII encryption
def _pii_keys():
    secret = str(settings.SECRET_KEY).encode("utf-8")
    enc_key = hmac.new(secret, b"nest:pii:enc:v1", hashlib.sha256).digest()
    mac_key = hmac.new(secret, b"nest:pii:mac:v1", hashlib.sha256).digest()
    return enc_key, mac_key


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < length:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return out[:length]


def encrypt_field(value):
    if value is None or value == "":
        return value
    text = str(value)
    if text.startswith(PII_PREFIX):
        return text
    nonce = os.urandom(12)
    enc_key, mac_key = _pii_keys()
    data = text.encode("utf-8")
    stream = _keystream(enc_key, nonce, len(data))
    ct = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()[:16]
    return PII_PREFIX + base64.urlsafe_b64encode(nonce + ct + tag).decode("ascii")


def decrypt_field(value):
    if value is None:
        return value
    text = str(value)
    if not text.startswith(PII_PREFIX):
        return text  # legacy plaintext row (pre-migration)
    raw = base64.urlsafe_b64decode(text[len(PII_PREFIX):].encode("ascii"))
    nonce, ct, tag = raw[:12], raw[12:-16], raw[-16:]
    enc_key, mac_key = _pii_keys()
    expect = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()[:16]
    if not constant_time_compare(tag, expect):
        raise ValueError("PII ciphertext integrity check failed")
    stream = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, stream)).decode("utf-8")


# --------------------------------------------------------------------------- masking
def mask_phone(value) -> str:
    s = str(value or "")
    if not s:
        return ""
    if len(s) >= 7:
        return s[:3] + "****" + s[-4:]
    return "*" * len(s)


def mask_id_number(value) -> str:
    s = str(value or "")
    if not s:
        return ""
    if len(s) >= 8:
        return s[:3] + "*" * (len(s) - 7) + s[-4:]
    return "*" * len(s)


def mask_email(value) -> str:
    s = str(value or "")
    if "@" not in s:
        return "***"
    local, domain = s.split("@", 1)
    if not local:
        return "***@" + domain
    return local[:1] + "***@" + domain
