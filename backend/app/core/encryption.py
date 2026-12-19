"""Authenticated encryption (AES-256-GCM) for user LLM credentials.

Keys are encrypted at rest; the master key comes from the
ENCRYPTION_MASTER_KEY env var, or is generated once into
storage/.enc.key (mode 0600). Decryption happens only in the
provider factory, in-memory, for the duration of a call.
"""
import base64
import json
import os
import secrets
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import REPO_ROOT, settings

_KEY_FILE = REPO_ROOT / "storage" / ".enc.key"
_NONCE_LEN = 12
_TAG_LEN = 16


def _master_key() -> bytes:
    if settings.encryption_master_key:
        raw = settings.encryption_master_key.encode("utf-8")
        if len(raw) < 16:
            # Pad short env keys to 32 bytes deterministically.
            raw = raw.ljust(32, b"\0")
        return raw[:32]
    if _KEY_FILE.exists():
        return base64.b64decode(_KEY_FILE.read_text().strip())
    key = secrets.token_bytes(32)
    _KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    _KEY_FILE.write_text(base64.b64encode(key).decode())
    try:
        os.chmod(_KEY_FILE, 0o600)
    except OSError:
        pass  # best-effort on filesystems without unix perms
    return key


def encrypt(plain: dict[str, Any]) -> str:
    """Encrypt a JSON payload -> base64(nonce || ciphertext+tag)."""
    key = _master_key()
    nonce = secrets.token_bytes(_NONCE_LEN)
    ct = AESGCM(key).encrypt(nonce, json.dumps(plain).encode(), None)
    return base64.b64encode(nonce + ct).decode()


def decrypt(token: str) -> dict[str, Any]:
    """Inverse of encrypt(). Raises ValueError on tamper/bad key."""
    key = _master_key()
    blob = base64.b64decode(token)
    nonce, ct = blob[:_NONCE_LEN], blob[_NONCE_LEN:]
    pt = AESGCM(key).decrypt(nonce, ct, None)
    return json.loads(pt)


def mask_api_key(key: str) -> str:
    """Safe representation for logs / API responses."""
    if len(key) <= 8:
        return "***"
    return f"{key[:4]}...{key[-4:]}"
