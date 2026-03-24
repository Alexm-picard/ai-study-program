"""Token encryption service using Fernet symmetric encryption."""

from cryptography.fernet import Fernet
from api.config import settings


class EncryptionService:
    """Service for encrypting and decrypting OAuth tokens."""

    def __init__(self):
        """Initialize encryption service with key from settings."""
        # In production, this should be stored in AWS Secrets Manager
        # For now, derive from secret_key
        key = settings.secret_key.encode()
        # Pad or truncate to 32 bytes for Fernet
        key = key[:32].ljust(32, b"0")
        # Fernet requires base64-encoded 32-byte key
        import base64

        self.fernet = Fernet(base64.urlsafe_b64encode(key))

    def encrypt(self, plaintext: str) -> bytes:
        """
        Encrypt a plaintext string.

        Args:
            plaintext: String to encrypt

        Returns:
            Encrypted bytes
        """
        return self.fernet.encrypt(plaintext.encode())

    def decrypt(self, ciphertext: bytes) -> str:
        """
        Decrypt ciphertext bytes.

        Args:
            ciphertext: Encrypted bytes

        Returns:
            Decrypted string
        """
        return self.fernet.decrypt(ciphertext).decode()


# Singleton instance
encryption_service = EncryptionService()
