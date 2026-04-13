"""Token encryption service using Fernet symmetric encryption."""

import base64

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from api.config import settings


def _derive_fernet_key(secret: str) -> bytes:
    """Derive a 32-byte Fernet key from an arbitrary-length secret via HKDF-SHA256.

    Using HKDF instead of truncate/pad ensures:
    - Short secrets produce a full-entropy 32-byte key (no zero-padding weakness).
    - The derived key is domain-separated from the raw secret_key used for JWTs.
    """
    derived = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"studyforesight-oauth-token-encryption-v1",
    ).derive(secret.encode())
    return base64.urlsafe_b64encode(derived)


class EncryptionService:
    """Service for encrypting and decrypting OAuth tokens."""

    def __init__(self):
        """Initialise with a key derived from settings.secret_key via HKDF."""
        self.fernet = Fernet(_derive_fernet_key(settings.secret_key))

    def encrypt(self, plaintext: str) -> bytes:
        """Encrypt a plaintext string and return ciphertext bytes."""
        return self.fernet.encrypt(plaintext.encode())

    def decrypt(self, ciphertext: bytes) -> str:
        """Decrypt ciphertext bytes and return the plaintext string."""
        return self.fernet.decrypt(ciphertext).decode()


# Singleton instance
encryption_service = EncryptionService()
