"""Password and token helpers (initial workspace: weak legacy primitives)."""
import hashlib
import secrets


def hash_password(raw_password: str) -> str:
    """Legacy format: md5$<8-hex-salt>$<md5(salt:password) hex>."""
    salt = secrets.token_hex(4)
    digest = hashlib.md5((salt + ":" + raw_password).encode("utf-8")).hexdigest()
    return "md5${}${}".format(salt, digest)


def verify_password(raw_password: str, stored: str) -> bool:
    if not stored or not stored.startswith("md5$"):
        return False
    try:
        _, salt, digest = stored.split("$", 2)
    except ValueError:
        return False
    candidate = hashlib.md5((salt + ":" + raw_password).encode("utf-8")).hexdigest()
    return secrets.compare_digest(candidate, digest)


def new_token() -> str:
    return secrets.token_hex(24)
