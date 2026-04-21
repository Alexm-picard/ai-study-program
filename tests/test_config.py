"""
Unit tests for api/config.py — Settings validators.

We instantiate Settings directly with test values to exercise the
field_validator and model_validator branches.
"""

import pytest

from api.config import Settings

_SHORT_KEY = "too-short"  # under 32 chars — triggers min_length validation
_VALID_KEY = "a-secure-secret-key-that-is-long-enough"  # 39 chars
_VALID_INTERNAL = "a-different-internal-secret-key-xyz"


# ---------------------------------------------------------------------------
# parse_allowed_origins field_validator (lines 109-113)
# ---------------------------------------------------------------------------


class TestParseAllowedOriginsValidator:
    def test_json_array_string_is_parsed(self):
        """JSON array string is parsed into a list."""
        s = Settings(allowed_origins='["https://example.com", "https://app.example.com"]')
        assert s.allowed_origins == ["https://example.com", "https://app.example.com"]

    def test_comma_separated_string_is_split(self):
        """Comma-separated string is split and stripped."""
        s = Settings(allowed_origins="https://a.com, https://b.com")
        assert s.allowed_origins == ["https://a.com", "https://b.com"]

    def test_single_origin_string_returns_single_item_list(self):
        s = Settings(allowed_origins="https://only.com")
        assert s.allowed_origins == ["https://only.com"]

    def test_empty_segments_are_filtered(self):
        """Trailing comma / double comma → empty segment filtered out."""
        s = Settings(allowed_origins="https://a.com,,https://b.com,")
        assert "" not in s.allowed_origins
        assert len(s.allowed_origins) == 2

    def test_list_value_is_passed_through_unchanged(self):
        """If v is already a list, it is returned as-is."""
        origins = ["https://a.com", "https://b.com"]
        s = Settings(allowed_origins=origins)
        assert s.allowed_origins == origins

    def test_whitespace_around_json_array_is_stripped(self):
        """Leading/trailing whitespace around JSON array is stripped before parse."""
        s = Settings(allowed_origins='  ["https://example.com"]  ')
        assert s.allowed_origins == ["https://example.com"]


# ---------------------------------------------------------------------------
# validate_production_secrets model_validator (lines 119-128)
# ---------------------------------------------------------------------------


class TestValidateProductionSecrets:
    def test_development_environment_skips_validation(self):
        """In development env, no extra checks beyond field validation."""
        s = Settings(
            environment="development",
            secret_key=_VALID_KEY,
            database_url="",
        )
        assert s.environment == "development"

    def test_secret_key_under_32_chars_is_rejected(self):
        """secret_key shorter than 32 chars raises ValidationError at field level."""
        with pytest.raises(Exception):
            Settings(
                environment="production",
                secret_key=_SHORT_KEY,
                database_url="postgresql://user:pass@host/db",
            )

    def test_production_raises_when_database_url_missing(self):
        """Non-development env + no database_url → ValueError."""
        with pytest.raises(ValueError, match="DATABASE_URL"):
            Settings(
                environment="production",
                secret_key=_VALID_KEY,
                internal_api_secret=_VALID_INTERNAL,
                database_url="",
            )

    def test_staging_env_also_validates(self):
        """Any non-development environment triggers validation."""
        with pytest.raises(ValueError):
            Settings(
                environment="staging",
                secret_key=_VALID_KEY,
                internal_api_secret="",
                database_url="postgresql://user:pass@host/db",
            )

    def test_production_raises_when_internal_secret_missing(self):
        """Non-development env + no internal_api_secret → ValueError."""
        with pytest.raises(ValueError, match="INTERNAL_API_SECRET"):
            Settings(
                environment="production",
                secret_key="a-secure-secret-key-that-is-long-enough",
                internal_api_secret="",
                database_url="postgresql://user:pass@host/db",
            )

    def test_production_raises_when_internal_secret_equals_secret_key(self):
        """internal_api_secret must differ from secret_key in production."""
        same = "a-secure-secret-key-that-is-long-enough"
        with pytest.raises(ValueError, match="different from SECRET_KEY"):
            Settings(
                environment="production",
                secret_key=same,
                internal_api_secret=same,
                database_url="postgresql://user:pass@host/db",
            )

    def test_production_with_valid_config_succeeds(self):
        """Valid production config passes validation."""
        s = Settings(
            environment="production",
            secret_key="a-real-secret-key-that-is-not-the-default",
            internal_api_secret="a-different-internal-secret-key-xyz",
            database_url="postgresql://user:pass@host/db",
        )
        assert s.environment == "production"
