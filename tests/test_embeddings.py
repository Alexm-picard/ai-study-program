"""
Unit tests for workers/embeddings.py — EmbeddingGenerator.

All HTTP calls to Cloudflare Workers AI are mocked via unittest.mock.patch
on the requests module. The circuit breaker is exercised directly.
These tests import the real module, bypassing the conftest stub.
"""

import importlib
import math
import sys
from unittest.mock import MagicMock, patch

import pytest


def _get_real_embeddings_module():
    """Import the real workers.embeddings module, bypassing the conftest stub."""
    original = sys.modules.pop("workers.embeddings", None)
    try:
        mod = importlib.import_module("workers.embeddings")
        return mod
    finally:
        if original is not None:
            sys.modules["workers.embeddings"] = original


def _make_normalized_embedding(dim=1024, value=0.1):
    """Create a normalized embedding vector."""
    raw = [value] * dim
    norm = math.sqrt(sum(x * x for x in raw))
    return [x / norm for x in raw]


def _make_cf_response(embeddings):
    """Build a mock Cloudflare API response dict."""
    return {
        "result": {
            "data": embeddings,
        }
    }


@pytest.fixture
def mod():
    return _get_real_embeddings_module()


@pytest.fixture
def generator(mod):
    """Return an EmbeddingGenerator with mocked circuit breaker."""
    with patch("workers.retry_utils.get_embedding_circuit_breaker") as mock_cb_getter:
        # Circuit breaker that just calls through
        cb = MagicMock()
        cb.call.side_effect = lambda fn, *args, **kwargs: fn(*args, **kwargs)
        mock_cb_getter.return_value = cb
        gen = mod.EmbeddingGenerator(
            model="@cf/baai/bge-large-en-v1.5",
            batch_size=5,
            timeout=10,
        )
    gen.circuit_breaker = MagicMock()
    gen.circuit_breaker.call.side_effect = lambda fn, *args, **kwargs: fn(*args, **kwargs)
    return gen


# ---------------------------------------------------------------------------
# EmbeddedChunk dataclass
# ---------------------------------------------------------------------------


class TestEmbeddedChunk:
    def test_stores_all_fields(self, mod):
        ec = mod.EmbeddedChunk(
            content="hello",
            embedding=[0.1] * 1024,
            chunk_index=2,
            token_count=10,
            metadata={"key": "val"},
        )
        assert ec.content == "hello"
        assert ec.chunk_index == 2
        assert ec.token_count == 10


# ---------------------------------------------------------------------------
# EmbeddingGenerator initialization
# ---------------------------------------------------------------------------


class TestEmbeddingGeneratorInit:
    def test_raises_when_credentials_missing(self, mod):
        from api.config import settings

        original_account = settings.cloudflare_account_id
        original_token = settings.cloudflare_api_token
        try:
            settings.cloudflare_account_id = ""
            settings.cloudflare_api_token = ""
            with pytest.raises(ValueError, match="credentials not configured"):
                mod.EmbeddingGenerator()
        finally:
            settings.cloudflare_account_id = original_account
            settings.cloudflare_api_token = original_token

    def test_builds_correct_api_endpoint(self, mod):
        from api.config import settings

        with patch("workers.retry_utils.get_embedding_circuit_breaker"):
            gen = mod.EmbeddingGenerator(model="@cf/baai/bge-large-en-v1.5")
        assert settings.cloudflare_account_id in gen.api_endpoint
        assert "@cf/baai/bge-large-en-v1.5" in gen.api_endpoint


# ---------------------------------------------------------------------------
# generate_embeddings — empty input
# ---------------------------------------------------------------------------


class TestGenerateEmbeddings:
    def test_returns_empty_list_for_empty_input(self, generator):
        result = generator.generate_embeddings([])
        assert result == []

    def test_returns_embedded_chunks_for_valid_input(self, generator, mod):
        emb = _make_normalized_embedding()
        mock_response = MagicMock()
        mock_response.json.return_value = _make_cf_response([emb])
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response):
            chunks = [{"content": "hello", "chunk_index": 0, "token_count": 5, "metadata": {}}]
            result = generator.generate_embeddings(chunks)

        assert len(result) == 1
        assert result[0].content == "hello"
        assert result[0].chunk_index == 0

    def test_processes_multiple_batches(self, generator, mod):
        generator.batch_size = 2
        emb = _make_normalized_embedding()
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()

        # Called twice (batch_size=2, 3 chunks → 2 batches)
        call_count = [0]

        def side_effect(*args, **kwargs):
            body = kwargs.get("json", {})
            n = len(body.get("text", []))
            mock_response.json.return_value = _make_cf_response([emb] * n)
            call_count[0] += 1
            return mock_response

        with patch("requests.post", side_effect=side_effect):
            chunks = [
                {"content": f"chunk{i}", "chunk_index": i, "token_count": 5, "metadata": {}}
                for i in range(3)
            ]
            result = generator.generate_embeddings(chunks)

        assert len(result) == 3
        assert call_count[0] == 2


# ---------------------------------------------------------------------------
# generate_single_embedding
# ---------------------------------------------------------------------------


class TestGenerateSingleEmbedding:
    def test_returns_1024_float_list(self, generator, mod):
        emb = _make_normalized_embedding()
        mock_response = MagicMock()
        mock_response.json.return_value = _make_cf_response([emb])
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response):
            result = generator.generate_single_embedding("test text")

        assert isinstance(result, list)
        assert len(result) == 1024

    def test_returns_empty_list_when_embeddings_empty(self, generator, mod):
        mock_response = MagicMock()
        mock_response.json.return_value = _make_cf_response([])
        mock_response.raise_for_status = MagicMock()

        # This case: generate_embeddings returns empty list → single_embedding returns []
        with patch.object(generator, "generate_embeddings", return_value=[]):
            result = generator.generate_single_embedding("text")
        assert result == []


# ---------------------------------------------------------------------------
# _validate_embedding
# ---------------------------------------------------------------------------


class TestValidateEmbedding:
    def test_raises_on_wrong_dimension(self, generator, mod):
        with pytest.raises(mod.EmbeddingGenerationError, match="dimension"):
            generator._validate_embedding([0.1] * 100)

    def test_raises_when_not_normalized(self, generator, mod):
        # Un-normalized: L2 norm >> 1.0
        emb = [1.0] * 1024
        with pytest.raises(mod.EmbeddingGenerationError, match="normalized"):
            generator._validate_embedding(emb)

    def test_accepts_normalized_embedding(self, generator, mod):
        emb = _make_normalized_embedding()
        # Should not raise
        generator._validate_embedding(emb)


# ---------------------------------------------------------------------------
# _generate_batch — error handling
# ---------------------------------------------------------------------------


class TestGenerateBatch:
    def test_raises_embedding_generation_error_on_unexpected_response(self, generator, mod):
        mock_response = MagicMock()
        mock_response.json.return_value = {"error": "bad request"}
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response):
            with pytest.raises(mod.EmbeddingGenerationError, match="Unexpected response"):
                generator._generate_batch(
                    [{"content": "text", "chunk_index": 0, "token_count": 5, "metadata": {}}]
                )

    def test_raises_on_batch_size_mismatch(self, generator, mod):
        emb = _make_normalized_embedding()
        mock_response = MagicMock()
        # Return 2 embeddings for 1 chunk input
        mock_response.json.return_value = _make_cf_response([emb, emb])
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response):
            with pytest.raises(mod.EmbeddingGenerationError, match="Mismatch"):
                generator._generate_batch(
                    [{"content": "one", "chunk_index": 0, "token_count": 5, "metadata": {}}]
                )

    def test_raises_embedding_timeout_error_on_timeout(self, generator, mod):
        import requests as req_lib

        with patch("requests.post", side_effect=req_lib.exceptions.Timeout("timed out")):
            with pytest.raises(mod.EmbeddingTimeoutError, match="timed out"):
                generator._generate_batch(
                    [{"content": "x", "chunk_index": 0, "token_count": 5, "metadata": {}}]
                )

    def test_handles_embedding_as_dict_format(self, generator, mod):
        emb = _make_normalized_embedding()
        # Some CF API versions return {"embedding": [...]} objects instead of raw lists
        mock_response = MagicMock()
        mock_response.json.return_value = _make_cf_response([{"embedding": emb}])
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response):
            result = generator._generate_batch(
                [{"content": "text", "chunk_index": 0, "token_count": 5, "metadata": {}}]
            )
        assert len(result) == 1
        assert len(result[0].embedding) == 1024


# ---------------------------------------------------------------------------
# _generate_batch_with_retry — error paths
# ---------------------------------------------------------------------------


class TestGenerateBatchWithRetry:
    def test_raises_embedding_generation_error_when_circuit_breaker_open(self, generator, mod):
        from workers.retry_utils import CircuitBreakerError

        generator.circuit_breaker.call.side_effect = CircuitBreakerError("open")

        with pytest.raises(mod.EmbeddingGenerationError, match="circuit breaker"):
            generator._generate_batch_with_retry(
                [{"content": "test", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                max_retries=3,
            )

    def test_retries_on_http_error_and_raises_after_max_retries(self, generator, mod):
        import requests as req_lib

        error_response = MagicMock()
        error_response.status_code = 500
        http_error = req_lib.exceptions.HTTPError("Server Error")
        http_error.response = error_response

        generator.circuit_breaker.call.side_effect = http_error

        with patch("time.sleep"):
            with pytest.raises(mod.EmbeddingGenerationError):
                generator._generate_batch_with_retry(
                    [{"content": "test", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                    max_retries=2,
                )

    def test_retries_on_rate_limit_429(self, generator, mod):
        import requests as req_lib

        error_response = MagicMock()
        error_response.status_code = 429
        http_error = req_lib.exceptions.HTTPError("Rate limited")
        http_error.response = error_response

        call_count = [0]
        emb = _make_normalized_embedding()

        def cb_side_effect(fn, *args, **kwargs):
            call_count[0] += 1
            if call_count[0] < 2:
                raise http_error
            return fn(*args, **kwargs)

        generator.circuit_breaker.call.side_effect = cb_side_effect

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = _make_cf_response([emb])

        with patch("requests.post", return_value=mock_response):
            with patch("time.sleep"):
                result = generator._generate_batch_with_retry(
                    [{"content": "test", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                    max_retries=3,
                )
        assert len(result) == 1


# ---------------------------------------------------------------------------
# get_embedding_generator singleton
# ---------------------------------------------------------------------------


class TestGenerateBatchWithRetryExtraPaths:
    def test_raises_embedding_timeout_error_after_max_timeout_retries(self, generator, mod):
        """Timeout on final attempt raises EmbeddingTimeoutError (line 185)."""
        import requests as req_lib

        generator.circuit_breaker.call.side_effect = req_lib.exceptions.Timeout("timed out")

        with patch("time.sleep"):
            with pytest.raises(mod.EmbeddingTimeoutError):
                generator._generate_batch_with_retry(
                    [{"content": "test", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                    max_retries=2,
                )

    def test_raises_rate_limit_error_after_max_429_retries(self, generator, mod):
        """429 on final attempt raises EmbeddingGenerationError (line 201)."""
        import requests as req_lib

        error_response = MagicMock()
        error_response.status_code = 429
        http_error = req_lib.exceptions.HTTPError("Rate limited")
        http_error.response = error_response

        generator.circuit_breaker.call.side_effect = http_error

        with patch("time.sleep"):
            with pytest.raises(mod.EmbeddingGenerationError, match="rate limit"):
                generator._generate_batch_with_retry(
                    [{"content": "test", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                    max_retries=2,
                )

    def test_raises_generic_error_after_max_generic_exception_retries(self, generator, mod):
        """Generic Exception on final attempt raises EmbeddingGenerationError (lines 218-227)."""
        generator.circuit_breaker.call.side_effect = Exception("some failure")

        with patch("time.sleep"):
            with pytest.raises(mod.EmbeddingGenerationError, match="Failed to generate"):
                generator._generate_batch_with_retry(
                    [{"content": "test", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                    max_retries=2,
                )

    def test_retries_and_succeeds_after_timeout_on_first_attempt(self, generator, mod):
        """Timeout on first attempt → sleep → second attempt succeeds (line 182-183)."""
        import requests as req_lib

        emb = _make_normalized_embedding()
        call_count = [0]

        def cb_side_effect(fn, *args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise req_lib.exceptions.Timeout("first timeout")
            return fn(*args, **kwargs)

        generator.circuit_breaker.call.side_effect = cb_side_effect

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = _make_cf_response([emb])

        with patch("requests.post", return_value=mock_response):
            with patch("time.sleep"):
                result = generator._generate_batch_with_retry(
                    [{"content": "text", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                    max_retries=3,
                )
        assert len(result) == 1

    def test_retries_and_succeeds_after_generic_exception_on_first_attempt(self, generator, mod):
        """Generic Exception on first attempt → sleep → retry succeeds (lines 220-221)."""
        emb = _make_normalized_embedding()
        call_count = [0]

        def cb_side_effect(fn, *args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise Exception("transient error")
            return fn(*args, **kwargs)

        generator.circuit_breaker.call.side_effect = cb_side_effect

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = _make_cf_response([emb])

        with patch("requests.post", return_value=mock_response):
            with patch("time.sleep"):
                result = generator._generate_batch_with_retry(
                    [{"content": "text", "chunk_index": 0, "token_count": 5, "metadata": {}}],
                    max_retries=3,
                )
        assert len(result) == 1


class TestGenerateBatchTimeout:
    def test_raises_embedding_timeout_error_on_requests_timeout(self, generator, mod):
        """_generate_batch raises EmbeddingTimeoutError on requests.exceptions.Timeout (line 253)."""
        import requests as req_lib

        with patch("requests.post", side_effect=req_lib.exceptions.Timeout("timeout")):
            with pytest.raises(mod.EmbeddingTimeoutError):
                generator._generate_batch(
                    [{"content": "x", "chunk_index": 0, "token_count": 5, "metadata": {}}]
                )

    def test_re_raises_other_exceptions_from_generate_batch(self, generator, mod):
        """Non-timeout exceptions from requests.post propagate unchanged (line 254-255)."""
        import requests as req_lib

        with patch("requests.post", side_effect=req_lib.exceptions.ConnectionError("refused")):
            with pytest.raises(req_lib.exceptions.ConnectionError):
                generator._generate_batch(
                    [{"content": "x", "chunk_index": 0, "token_count": 5, "metadata": {}}]
                )


class TestGetEmbeddingGenerator:
    def test_returns_embedding_generator_instance(self, mod):
        mod._embedding_generator_instance = None
        mock_gen = MagicMock()
        with patch.object(mod, "EmbeddingGenerator", return_value=mock_gen):
            result = mod.get_embedding_generator()
        assert result is mock_gen
        mod._embedding_generator_instance = None

    def test_returns_same_instance_on_repeated_calls(self, mod):
        mod._embedding_generator_instance = None
        mock_gen = MagicMock()
        with patch.object(mod, "EmbeddingGenerator", return_value=mock_gen):
            r1 = mod.get_embedding_generator()
            r2 = mod.get_embedding_generator()
        assert r1 is r2
        mod._embedding_generator_instance = None

    def test_does_not_create_new_instance_when_already_set(self, mod):
        existing = MagicMock()
        mod._embedding_generator_instance = existing
        result = mod.get_embedding_generator()
        assert result is existing
        mod._embedding_generator_instance = None
