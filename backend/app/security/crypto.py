"""Envelope encryption for webhook signing secrets and key generation."""

import base64
import hashlib
import os
import secrets

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


def _get_master_fernet() -> Fernet:
    """Derive a valid 32-byte URL-safe base64 Fernet master key from config."""
    raw = get_settings().SECRET_ENCRYPTION_KEY.encode("utf-8")
    try:
        return Fernet(raw)
    except Exception:
        digest = hashlib.sha256(raw).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> tuple[str, str, str]:
    """Encrypt a secret using a per-secret AES-256-GCM DEK wrapped by the master key.

    Returns:
        (encrypted_secret_b64, wrapped_dek_b64, hint)
    """
    dek = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    ciphertext = AESGCM(dek).encrypt(nonce, plaintext.encode("utf-8"), None)
    encrypted_secret = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
    wrapped_dek = _get_master_fernet().encrypt(dek).decode("ascii")
    hint = f"...{plaintext[-4:]}" if len(plaintext) >= 4 else "****"
    return encrypted_secret, wrapped_dek, hint


def decrypt_secret(encrypted_secret: str, wrapped_dek: str) -> str:
    """Unwrap the DEK using the master key and decrypt the signing secret."""
    dek = _get_master_fernet().decrypt(wrapped_dek.encode("ascii"))
    raw = base64.urlsafe_b64decode(encrypted_secret.encode("ascii"))
    nonce, ciphertext = raw[:12], raw[12:]
    plaintext = AESGCM(dek).decrypt(nonce, ciphertext, None)
    return plaintext.decode("utf-8")


def generate_signing_secret() -> str:
    """Generate a high-entropy webhook signing secret."""
    return f"whsec_{secrets.token_urlsafe(32)}"


def generate_api_key() -> tuple[str, str, str]:
    """Generate a workspace API key, returning (full_key, prefix, sha256_hash)."""
    token = secrets.token_urlsafe(32)
    full_key = f"hf_live_{token}"
    prefix = full_key[:16]
    key_hash = hashlib.sha256(full_key.encode("utf-8")).hexdigest()
    return full_key, prefix, key_hash
