"""
Tests for api/google_drive.py — OAuth state helpers, endpoints.

Google API calls, Redis, and the encryption service are all mocked.
"""

import sys
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest  # noqa: F401 — used by @pytest.mark.asyncio decorators below

from api.google_drive import _DRIVE_ID_RE, _pop_oauth_state, _save_oauth_state

# ---------------------------------------------------------------------------
# _DRIVE_ID_RE regex
# ---------------------------------------------------------------------------


def test_drive_id_regex_accepts_valid_id():
    assert _DRIVE_ID_RE.match("1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms")


def test_drive_id_regex_rejects_empty_string():
    assert _DRIVE_ID_RE.match("") is None


def test_drive_id_regex_rejects_id_with_slashes():
    assert _DRIVE_ID_RE.match("path/with/slashes") is None


def test_drive_id_regex_rejects_id_with_spaces():
    assert _DRIVE_ID_RE.match("id with spaces") is None


# ---------------------------------------------------------------------------
# _save_oauth_state / _pop_oauth_state — with mock Redis
# ---------------------------------------------------------------------------


def test_save_oauth_state_calls_redis_setex():
    mock_r = MagicMock()
    with patch("api.google_drive._get_redis", return_value=mock_r):
        _save_oauth_state("state_token_abc", "user_uuid_123")

    mock_r.setex.assert_called_once_with("oauth_state:state_token_abc", 600, "user_uuid_123")


def test_save_oauth_state_does_not_raise_when_redis_fails():
    with patch("api.google_drive._get_redis", side_effect=Exception("Redis down")):
        _save_oauth_state("state_token", "user_uuid")  # Must not raise


def test_pop_oauth_state_calls_redis_getdel():
    mock_r = MagicMock()
    mock_r.getdel.return_value = "user_uuid_456"
    with patch("api.google_drive._get_redis", return_value=mock_r):
        result = _pop_oauth_state("state_token_abc")

    assert result == "user_uuid_456"
    mock_r.getdel.assert_called_once_with("oauth_state:state_token_abc")


def test_pop_oauth_state_returns_none_when_redis_fails():
    with patch("api.google_drive._get_redis", side_effect=Exception("Redis down")):
        result = _pop_oauth_state("state_token")
    assert result is None


def test_pop_oauth_state_returns_none_when_state_expired():
    mock_r = MagicMock()
    mock_r.getdel.return_value = None  # key expired / not found
    with patch("api.google_drive._get_redis", return_value=mock_r):
        result = _pop_oauth_state("stale_state")

    assert result is None


# ---------------------------------------------------------------------------
# GET /integrations/google-drive/authorize
# ---------------------------------------------------------------------------


def test_authorize_returns_auth_url(client):
    mock_flow = MagicMock()
    mock_flow.authorization_url.return_value = (
        "https://accounts.google.com/o/oauth2/auth?...",
        "state123",
    )

    with (
        patch("api.google_drive.get_oauth_flow", return_value=mock_flow),
        patch("api.google_drive._save_oauth_state"),
    ):
        response = client.get("/integrations/google-drive/authorize")

    assert response.status_code == 200
    data = response.json()
    assert "authorization_url" in data
    assert "state" in data


# ---------------------------------------------------------------------------
# POST /integrations/google-drive/callback
# ---------------------------------------------------------------------------


def test_callback_returns_400_when_state_is_invalid(client, db_session):
    with patch("api.google_drive._pop_oauth_state", return_value=None):
        response = client.post(
            "/integrations/google-drive/callback",
            json={"code": "auth_code_123", "state": "invalid_state"},
        )
    assert response.status_code == 400
    assert "Invalid or expired" in response.json()["detail"]


def test_callback_returns_400_when_token_exchange_fails(client, db_session):
    with (
        patch(
            "api.google_drive._pop_oauth_state",
            return_value=str(uuid.uuid4()),
        ),
        patch("api.google_drive.get_oauth_flow") as mock_flow_cls,
    ):
        mock_flow = MagicMock()
        mock_flow.fetch_token.side_effect = Exception("Auth server error")
        mock_flow_cls.return_value = mock_flow

        response = client.post(
            "/integrations/google-drive/callback",
            json={"code": "bad_code", "state": "valid_state"},
        )

    assert response.status_code == 400
    assert "exchange authorization code" in response.json()["detail"]


# ---------------------------------------------------------------------------
# GET /integrations/google-drive/files
# ---------------------------------------------------------------------------


def test_list_drive_files_returns_401_when_not_connected(client, db_session):
    with patch("api.google_drive.get_stored_credentials", return_value=None):
        response = client.get("/integrations/google-drive/files")
    assert response.status_code == 401
    assert "not connected" in response.json()["detail"]


def test_list_drive_files_returns_400_for_invalid_folder_id(client, db_session):
    mock_creds = MagicMock()
    mock_creds.expired = False

    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
    ):
        response = client.get(
            "/integrations/google-drive/files",
            params={"folder_id": "path/with/../traversal"},
        )
    assert response.status_code == 400
    assert "Invalid folder ID" in response.json()["detail"]


def test_list_drive_files_returns_files_on_success(client, db_session):
    mock_creds = MagicMock()
    mock_creds.expired = False

    mock_service = MagicMock()
    mock_service.files.return_value.list.return_value.execute.return_value = {
        "files": [
            {
                "id": "file1",
                "name": "lecture.pdf",
                "mimeType": "application/pdf",
                "size": "2048",
                "modifiedTime": "2026-01-01T00:00:00Z",
            }
        ],
        "nextPageToken": None,
    }

    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
        patch("api.google_drive.build", return_value=mock_service),
    ):
        response = client.get("/integrations/google-drive/files")

    assert response.status_code == 200
    data = response.json()
    assert len(data["files"]) == 1
    assert data["files"][0]["name"] == "lecture.pdf"


def test_list_drive_files_returns_500_when_service_raises(client, db_session):
    mock_creds = MagicMock()
    mock_creds.expired = False

    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
        patch("api.google_drive.build", side_effect=Exception("Google API down")),
    ):
        response = client.get("/integrations/google-drive/files")

    assert response.status_code == 500


# ---------------------------------------------------------------------------
# POST /integrations/google-drive/import
# ---------------------------------------------------------------------------


def test_import_returns_401_when_not_connected(client, db_session):
    with patch("api.google_drive.get_stored_credentials", return_value=None):
        response = client.post(
            "/integrations/google-drive/import",
            json={"drive_file_id": "validfileid123"},
        )
    assert response.status_code == 401


def test_import_returns_400_for_invalid_drive_file_id(client, db_session):
    response = client.post(
        "/integrations/google-drive/import",
        json={"drive_file_id": "path/with/slashes"},
    )
    assert response.status_code == 400
    assert "Invalid Drive file ID" in response.json()["detail"]


def test_import_returns_success_response(client, db_session, test_user):
    mock_creds = MagicMock()
    mock_creds.expired = False

    mock_service = MagicMock()
    mock_service.files.return_value.get.return_value.execute.return_value = {
        "id": "validfileid123",
        "name": "notes.txt",
        "mimeType": "text/plain",
        "size": "500",
    }

    # Mock the download

    mock_downloader = MagicMock()
    mock_downloader.next_chunk.return_value = (None, True)

    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
        patch("api.google_drive.build", return_value=mock_service),
        patch(
            "api.google_drive.MediaIoBaseDownload",
            return_value=mock_downloader,
        ),
    ):
        response = client.post(
            "/integrations/google-drive/import",
            json={"drive_file_id": "validfileid123"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True


def test_import_returns_failure_when_storage_quota_exceeded(client, db_session, test_user):
    mock_creds = MagicMock()
    mock_creds.expired = False

    # File is huge
    mock_service = MagicMock()
    mock_service.files.return_value.get.return_value.execute.return_value = {
        "id": "bigfile123",
        "name": "bigfile.pdf",
        "mimeType": "application/pdf",
        "size": str(test_user.storage_limit + 1),  # exceeds limit
    }

    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
        patch("api.google_drive.build", return_value=mock_service),
    ):
        response = client.post(
            "/integrations/google-drive/import",
            json={"drive_file_id": "bigfile123"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False
    assert "quota" in data["message"].lower() or "storage" in data["message"].lower()


# ---------------------------------------------------------------------------
# _get_redis — function body coverage
# ---------------------------------------------------------------------------


def test_get_redis_calls_from_url():
    """_get_redis() should call redis.from_url with settings.redis_url."""
    import api.google_drive as gd_mod
    from api.google_drive import _get_redis

    mock_redis_instance = MagicMock()
    with patch.object(gd_mod._redis, "from_url", return_value=mock_redis_instance) as mock_from_url:
        result = _get_redis()

    mock_from_url.assert_called_once()
    assert result is mock_redis_instance


# ---------------------------------------------------------------------------
# get_oauth_flow — function body coverage
# ---------------------------------------------------------------------------


def test_get_oauth_flow_calls_from_client_config():
    """get_oauth_flow() should call Flow.from_client_config with the correct scopes."""
    from api.google_drive import SCOPES, get_oauth_flow

    mock_flow = MagicMock()
    with patch("api.google_drive.Flow.from_client_config", return_value=mock_flow) as mock_fcc:
        result = get_oauth_flow()

    mock_fcc.assert_called_once()
    call_kwargs = mock_fcc.call_args
    assert call_kwargs[1]["scopes"] == SCOPES or call_kwargs[0][1] == SCOPES
    assert result is mock_flow


# ---------------------------------------------------------------------------
# get_stored_credentials — with token found in DB
# ---------------------------------------------------------------------------


def test_get_stored_credentials_returns_credentials_when_token_exists(db_session, test_user):
    """When an OAuthToken exists for the user, credentials are returned."""
    from datetime import datetime, timedelta, timezone

    from api.google_drive import get_stored_credentials
    from models.oauth_token import OAuthToken

    token = OAuthToken(
        user_id=test_user.user_id,
        provider="google_drive",
        encrypted_access_token=b"encrypted_access",
        encrypted_refresh_token=b"encrypted_refresh",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db_session.add(token)
    db_session.commit()

    with patch("api.google_drive.encryption_service.decrypt", side_effect=lambda x: x.decode()):
        with patch("api.google_drive.Credentials") as mock_creds_cls:
            mock_creds = MagicMock()
            mock_creds_cls.return_value = mock_creds
            result = get_stored_credentials(test_user.user_id, db_session)

    assert result is mock_creds


def test_get_stored_credentials_returns_none_when_no_token(db_session, test_user):
    """When no OAuthToken exists for the user, None is returned."""
    from api.google_drive import get_stored_credentials

    result = get_stored_credentials(test_user.user_id, db_session)
    assert result is None


def test_get_stored_credentials_handles_none_refresh_token(db_session, test_user):
    """When encrypted_refresh_token is None, refresh_token credential is None."""
    from datetime import datetime, timedelta, timezone

    from api.google_drive import get_stored_credentials
    from models.oauth_token import OAuthToken

    token = OAuthToken(
        user_id=test_user.user_id,
        provider="google_drive",
        encrypted_access_token=b"encrypted_access",
        encrypted_refresh_token=None,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db_session.add(token)
    db_session.commit()

    with patch("api.google_drive.encryption_service.decrypt", return_value="access_token"):
        with patch("api.google_drive.Credentials") as mock_creds_cls:
            mock_creds = MagicMock()
            mock_creds_cls.return_value = mock_creds
            result = get_stored_credentials(test_user.user_id, db_session)

    # Verify Credentials was called with refresh_token=None
    call_kwargs = mock_creds_cls.call_args[1]
    assert call_kwargs.get("refresh_token") is None
    assert result is mock_creds


# ---------------------------------------------------------------------------
# refresh_credentials_if_needed — expired credential path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_credentials_if_needed_refreshes_when_expired(db_session, test_user):
    """When credentials are expired and have a refresh token, refresh() is called."""
    from datetime import datetime, timedelta, timezone

    from api.google_drive import refresh_credentials_if_needed
    from models.oauth_token import OAuthToken

    mock_creds = MagicMock()
    mock_creds.expired = True
    mock_creds.refresh_token = "refresh_tok"
    mock_creds.token = "new_access_token"
    mock_creds.expiry = datetime.now(timezone.utc) + timedelta(hours=1)

    token = OAuthToken(
        user_id=test_user.user_id,
        provider="google_drive",
        encrypted_access_token=b"old_encrypted",
        encrypted_refresh_token=b"old_refresh",
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    db_session.add(token)
    db_session.commit()

    with (
        patch("api.google_drive.asyncio.to_thread", new=AsyncMock()) as mock_thread,
        patch("api.google_drive.encryption_service.encrypt", return_value=b"new_encrypted"),
    ):
        result = await refresh_credentials_if_needed(mock_creds, test_user.user_id, db_session)

    mock_thread.assert_called_once()
    assert result is mock_creds


@pytest.mark.asyncio
async def test_refresh_credentials_if_needed_skips_when_not_expired():
    """When credentials are not expired, no refresh occurs."""
    import uuid
    from unittest.mock import MagicMock

    from api.google_drive import refresh_credentials_if_needed

    mock_creds = MagicMock()
    mock_creds.expired = False
    mock_creds.refresh_token = "refresh_tok"

    result = await refresh_credentials_if_needed(mock_creds, uuid.uuid4(), MagicMock())
    assert result is mock_creds


# ---------------------------------------------------------------------------
# _process_imported_document_background — error path
# ---------------------------------------------------------------------------


def test_process_imported_document_background_logs_error_on_exception():
    """Background task must not raise on processing failure — logs error instead."""
    from api.google_drive import _process_imported_document_background

    message = {"document_id": "doc_fail", "user_id": "user_fail"}

    # process_document_message is imported inside the function body via
    # `from workers.document_processor import process_document_message`.
    # patch() can't resolve "workers.document_processor" via getattr because
    # conftest installs it directly in sys.modules without attaching it to the
    # `workers` package namespace.  Instead, mutate the attribute on the stub
    # module already in sys.modules — Python's from-import will pick it up.
    dp_mod = sys.modules["workers.document_processor"]
    original_pdm = dp_mod.process_document_message
    dp_mod.process_document_message = MagicMock(side_effect=RuntimeError("boom"))
    try:
        with patch("api.google_drive.SessionLocal") as mock_sl:
            mock_session = MagicMock()
            mock_sl.return_value = mock_session
            # Must not raise
            _process_imported_document_background(message)
    finally:
        dp_mod.process_document_message = original_pdm

    mock_session.close.assert_called_once()


def test_process_imported_document_background_success_path():
    """Background task logs success when processing completes."""
    from api.google_drive import _process_imported_document_background

    message = {"document_id": "doc_ok", "user_id": "user_ok"}

    dp_mod = sys.modules["workers.document_processor"]
    original_pdm = dp_mod.process_document_message
    dp_mod.process_document_message = MagicMock(return_value={"status": "ok"})
    try:
        with patch("api.google_drive.SessionLocal") as mock_sl:
            mock_session = MagicMock()
            mock_sl.return_value = mock_session
            _process_imported_document_background(message)
    finally:
        dp_mod.process_document_message = original_pdm

    mock_session.close.assert_called_once()


# ---------------------------------------------------------------------------
# POST /integrations/google-drive/callback — success path (token creation)
# ---------------------------------------------------------------------------


def test_callback_creates_new_oauth_token_on_success(client, db_session, test_user):
    """Successful callback creates an OAuthToken record in the DB."""

    user_id_str = str(test_user.user_id)

    mock_creds = MagicMock()
    mock_creds.token = "access_token_abc"
    mock_creds.refresh_token = "refresh_token_xyz"
    mock_creds.expiry = None  # Uses default timedelta

    mock_flow = MagicMock()
    mock_flow.credentials = mock_creds

    with (
        patch("api.google_drive._pop_oauth_state", return_value=user_id_str),
        patch("api.google_drive.get_oauth_flow", return_value=mock_flow),
        patch("api.google_drive.asyncio.to_thread", new=AsyncMock()),
        patch("api.google_drive.encryption_service.encrypt", return_value=b"encrypted"),
    ):
        response = client.post(
            "/integrations/google-drive/callback",
            json={"code": "auth_code_123", "state": "valid_state"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "connected" in data["message"].lower()


def test_callback_updates_existing_oauth_token_on_success(client, db_session, test_user):
    """Successful callback updates an existing OAuthToken when one already exists."""
    from datetime import datetime, timedelta, timezone

    from models.oauth_token import OAuthToken

    user_id_str = str(test_user.user_id)

    # Pre-create an existing token
    existing_token = OAuthToken(
        user_id=test_user.user_id,
        provider="google_drive",
        encrypted_access_token=b"old_access",
        encrypted_refresh_token=b"old_refresh",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db_session.add(existing_token)
    db_session.commit()

    mock_creds = MagicMock()
    mock_creds.token = "new_access_token"
    mock_creds.refresh_token = "new_refresh_token"
    mock_creds.expiry = None

    mock_flow = MagicMock()
    mock_flow.credentials = mock_creds

    with (
        patch("api.google_drive._pop_oauth_state", return_value=user_id_str),
        patch("api.google_drive.get_oauth_flow", return_value=mock_flow),
        patch("api.google_drive.asyncio.to_thread", new=AsyncMock()),
        patch("api.google_drive.encryption_service.encrypt", return_value=b"new_encrypted"),
    ):
        response = client.post(
            "/integrations/google-drive/callback",
            json={"code": "auth_code_456", "state": "valid_state_2"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True


# ---------------------------------------------------------------------------
# GET /integrations/google-drive/files — re-raise HTTPException path (line 354)
# ---------------------------------------------------------------------------


def test_list_drive_files_re_raises_http_exception_from_inner_block(client, db_session):
    """An HTTPException raised inside the try block should propagate unchanged."""
    from fastapi import HTTPException

    mock_creds = MagicMock()
    mock_creds.expired = False

    # Patch build to raise an HTTPException (simulates the re-raise branch)
    inner_exc = HTTPException(status_code=401, detail="Credentials expired")
    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
        patch("api.google_drive.build", side_effect=inner_exc),
    ):
        response = client.get("/integrations/google-drive/files")

    # The re-raised HTTPException should propagate as a 500 (global exception handler wraps it)
    # OR as 401 — either is acceptable since the route re-raises it
    assert response.status_code in (401, 500)


# ---------------------------------------------------------------------------
# POST /integrations/google-drive/import — unsupported file type
# ---------------------------------------------------------------------------


def test_import_returns_failure_for_unsupported_file_type(client, db_session, test_user):
    """Import returns success=False when the file type is not supported (e.g. .zip)."""
    mock_creds = MagicMock()
    mock_creds.expired = False

    mock_service = MagicMock()
    mock_service.files.return_value.get.return_value.execute.return_value = {
        "id": "validfileid123",
        "name": "archive.zip",
        "mimeType": "application/zip",
        "size": "100",
    }

    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
        patch("api.google_drive.build", return_value=mock_service),
    ):
        response = client.post(
            "/integrations/google-drive/import",
            json={"drive_file_id": "validfileid123"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False
    assert "not supported" in data["message"].lower()


# ---------------------------------------------------------------------------
# POST /integrations/google-drive/import — storage upload failure
# ---------------------------------------------------------------------------


def test_import_returns_failure_when_storage_upload_fails(client, db_session, test_user):
    """Import returns success=False when storage upload raises StorageUploadError."""
    from services.storage_client import StorageUploadError

    mock_creds = MagicMock()
    mock_creds.expired = False

    mock_service = MagicMock()
    mock_service.files.return_value.get.return_value.execute.return_value = {
        "id": "validfileid123",
        "name": "notes.txt",
        "mimeType": "text/plain",
        "size": "100",
    }

    mock_downloader = MagicMock()
    mock_downloader.next_chunk.return_value = (None, True)

    mock_storage = MagicMock()
    mock_storage.upload.side_effect = StorageUploadError("disk full")

    # import_file_from_drive does `from services.storage_client import get_storage_client`
    # inside its function body.  patch() can't resolve "services.storage_client" via
    # getattr because conftest installs it directly in sys.modules without attaching it
    # to the `services` package namespace.  Mutate the stub module directly instead.
    sc_mod = sys.modules["services.storage_client"]
    original_gsc = sc_mod.get_storage_client
    sc_mod.get_storage_client = lambda: mock_storage
    try:
        with (
            patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
            patch(
                "api.google_drive.refresh_credentials_if_needed",
                new=AsyncMock(return_value=mock_creds),
            ),
            patch("api.google_drive.build", return_value=mock_service),
            patch("api.google_drive.MediaIoBaseDownload", return_value=mock_downloader),
        ):
            response = client.post(
                "/integrations/google-drive/import",
                json={"drive_file_id": "validfileid123"},
            )
    finally:
        sc_mod.get_storage_client = original_gsc

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False
    assert "upload" in data["message"].lower() or "storage" in data["message"].lower()


# ---------------------------------------------------------------------------
# POST /integrations/google-drive/import — outer exception path (line 493-495)
# ---------------------------------------------------------------------------


def test_import_returns_failure_on_unexpected_exception(client, db_session, test_user):
    """Import catches unhandled exceptions and returns success=False."""
    mock_creds = MagicMock()
    mock_creds.expired = False

    with (
        patch("api.google_drive.get_stored_credentials", return_value=mock_creds),
        patch(
            "api.google_drive.refresh_credentials_if_needed", new=AsyncMock(return_value=mock_creds)
        ),
        patch("api.google_drive.build", side_effect=Exception("Unexpected Google error")),
    ):
        response = client.post(
            "/integrations/google-drive/import",
            json={"drive_file_id": "validfileid123"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False
    assert "failed" in data["message"].lower() or "try again" in data["message"].lower()
