"""Unit tests for the rotation-capable Fernet wrapper.

These tests exercise the MultiFernet path directly rather than going
through the ``encryption_service`` module-level singleton, because that
singleton is bound at import time to the current ``settings.secret_key``.
"""

import importlib

from cryptography.fernet import InvalidToken


def _reload_encryption_with_keys(monkeypatch, primary: str, previous: str = ""):
    """Re-import services.encryption with overridden secret_key values.

    The module captures ``settings.secret_key`` + ``settings.previous_secret_keys``
    at import time, so we monkeypatch the settings object and re-import to
    produce a fresh service instance backed by the overrides.
    """
    from api import config

    monkeypatch.setattr(config.settings, "secret_key", primary, raising=False)
    monkeypatch.setattr(config.settings, "previous_secret_keys", previous, raising=False)
    import services.encryption as enc

    importlib.reload(enc)
    return enc


def test_encrypt_decrypt_round_trip(monkeypatch):
    enc = _reload_encryption_with_keys(monkeypatch, "a" * 40)
    svc = enc.EncryptionService()
    token = svc.encrypt("hello-secret")
    assert svc.decrypt(token) == "hello-secret"


def test_decrypt_succeeds_after_rotation_when_previous_key_listed(monkeypatch):
    """Ciphertext from the old key must still decrypt after rotation, as long
    as the old key is in PREVIOUS_SECRET_KEYS. This is the core rotation
    invariant — without it, rotating SECRET_KEY would break every row.
    """
    # Phase 1: write a token with the *old* key.
    enc = _reload_encryption_with_keys(monkeypatch, "old-secret-key-pad-to-40-bytes-xxxx")
    svc_old = enc.EncryptionService()
    ciphertext = svc_old.encrypt("persistent-oauth-token")

    # Phase 2: rotate. New primary + previous is the old key.
    enc = _reload_encryption_with_keys(
        monkeypatch,
        primary="new-secret-key-pad-to-40-bytes-xxxx",
        previous="old-secret-key-pad-to-40-bytes-xxxx",
    )
    svc_new = enc.EncryptionService()
    assert svc_new.decrypt(ciphertext) == "persistent-oauth-token"


def test_decrypt_fails_when_previous_key_not_listed(monkeypatch):
    """If the operator forgets to set PREVIOUS_SECRET_KEYS during rotation,
    old ciphertext should fail to decrypt — this is the diagnostic that tells
    them something went wrong, not a silent partial read.
    """
    enc = _reload_encryption_with_keys(monkeypatch, "old-secret-key-pad-to-40-bytes-xxxx")
    svc_old = enc.EncryptionService()
    ciphertext = svc_old.encrypt("persistent-oauth-token")

    enc = _reload_encryption_with_keys(
        monkeypatch,
        primary="new-secret-key-pad-to-40-bytes-xxxx",
        previous="",  # <- misconfigured rotation
    )
    svc_new = enc.EncryptionService()
    try:
        svc_new.decrypt(ciphertext)
        raise AssertionError("expected InvalidToken but decryption succeeded")
    except InvalidToken:
        pass


def test_new_writes_always_use_current_primary(monkeypatch):
    """After rotation, newly-encrypted ciphertext must not decrypt under the
    previous key alone — otherwise the 'previous keys are read-only' guarantee
    is broken.
    """
    enc = _reload_encryption_with_keys(
        monkeypatch,
        primary="new-secret-key-pad-to-40-bytes-xxxx",
        previous="old-secret-key-pad-to-40-bytes-xxxx",
    )
    svc = enc.EncryptionService()
    ciphertext = svc.encrypt("fresh-write")

    # A service whose primary is the OLD key (no previous) must not decrypt it.
    enc_old_only = _reload_encryption_with_keys(
        monkeypatch, primary="old-secret-key-pad-to-40-bytes-xxxx"
    )
    svc_old_only = enc_old_only.EncryptionService()
    try:
        svc_old_only.decrypt(ciphertext)
        raise AssertionError("expected InvalidToken: new writes leaked into old-key scope")
    except InvalidToken:
        pass


def test_rotate_reencrypts_under_current_primary(monkeypatch):
    """``rotate()`` upgrades an old-key ciphertext to the current primary so
    backfill jobs can walk the oauth_tokens table post-rotation.
    """
    enc = _reload_encryption_with_keys(monkeypatch, "old-secret-key-pad-to-40-bytes-xxxx")
    svc_old = enc.EncryptionService()
    old_ct = svc_old.encrypt("refreshable-token")

    enc = _reload_encryption_with_keys(
        monkeypatch,
        primary="new-secret-key-pad-to-40-bytes-xxxx",
        previous="old-secret-key-pad-to-40-bytes-xxxx",
    )
    svc_new = enc.EncryptionService()
    new_ct = svc_new.rotate(old_ct)

    # After rotation the ciphertext must decrypt even without the previous
    # key in the list — it's been re-encrypted under the new primary.
    enc_primary_only = _reload_encryption_with_keys(
        monkeypatch, primary="new-secret-key-pad-to-40-bytes-xxxx"
    )
    svc_primary_only = enc_primary_only.EncryptionService()
    assert svc_primary_only.decrypt(new_ct) == "refreshable-token"
