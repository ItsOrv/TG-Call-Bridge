import hashlib
import secrets


def generate_secret() -> str:
    return secrets.token_urlsafe(24)


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def verify_secret(secret: str, secret_hash: str) -> bool:
    if not secret_hash:
        return False
    return secrets.compare_digest(
        hashlib.sha256(secret.encode("utf-8")).hexdigest(), secret_hash
    )
