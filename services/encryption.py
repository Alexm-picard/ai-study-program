"""Token encryption service using Fernet symmetric encryption.

Supports *rotation* via Fernet's ``MultiFernet``: the primary key derived
from ``settings.secret_key`` is used for all new writes, and any number of
*previous* keys (set via ``PREVIOUS_SECRET_KEYS`` as a comma-separated list)
are still consulted on decrypt. This lets operators rotate ``SECRET_KEY``
without forcing every user to re-authenticate — see
``docs/deployment/SECRET_ROTATION.md`` for the full runbook.
"""

import base64

from cryptography.fernet import Fernet, MultiFernet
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


def _parse_previous_secrets(raw: str) -> list[str]:
    """Parse the ``PREVIOUS_SECRET_KEYS`` env var into a clean list.

    Blank entries are dropped. The primary ``secret_key`` is never returned
    here — callers prepend it themselves so ordering (primary first) is
    explicit at the call site.
    """
    if not raw:
        return []
    return [s.strip() for s in raw.split(",") if s.strip()]


class EncryptionService:
    """Encrypt / decrypt OAuth tokens with key rotation support.

    - ``encrypt`` always uses the *current* ``secret_key`` — the first key
      in the MultiFernet list is the one used for new writes.
    - ``decrypt`` tries the current key first, then every previous key in
      order. Decryption succeeds if any key matches; it fails only if none
      do — exactly the semantics operators want mid-rotation.
    """

    def __init__(self):
        primary = Fernet(_derive_fernet_key(settings.secret_key))
        previous = [
            Fernet(_derive_fernet_key(s))
            for s in _parse_previous_secrets(settings.previous_secret_keys)
        ]
        # MultiFernet: head is the encrypt key; all keys are decrypt-tried.
        self._multifernet = MultiFernet([primary, *previous])

    def encrypt(self, plaintext: str) -> bytes:
        """Encrypt a plaintext string and return ciphertext bytes."""
        return self._multifernet.encrypt(plaintext.encode())

    def decrypt(self, ciphertext: bytes) -> str:
        """Decrypt ciphertext bytes and return the plaintext string.

        Transparently falls back through previous keys until one succeeds,
        or raises ``cryptography.fernet.InvalidToken`` when none do.
        """
        return self._multifernet.decrypt(ciphertext).decode()

    def rotate(self, ciphertext: bytes) -> bytes:
        """Re-encrypt *ciphertext* under the current primary key.

        Useful for a background job that walks the ``oauth_tokens`` table
        mid-rotation and upgrades rows to the new primary, so
        ``PREVIOUS_SECRET_KEYS`` can eventually be unset.
        """
        return self._multifernet.rotate(ciphertext)


# Singleton instance
encryption_service = EncryptionService()
