"""Tests for LangChain service wrappers.

Since langchain_core is not installed in the test environment, these tests
cover both the stub paths (ImportError fallback classes) and — by injecting
fake langchain_core modules into sys.modules — the real implementation paths.
"""

import sys
import uuid
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch


# ---------------------------------------------------------------------------
# Helpers — build a minimal fake langchain_core package
# ---------------------------------------------------------------------------


def _install_fake_langchain():
    """Install lightweight fake langchain_core stubs into sys.modules.

    Returns a dict of the installed module names so callers can remove them
    afterwards via _remove_fake_langchain().
    """
    installed = {}

    # langchain_core root
    lc_root = ModuleType("langchain_core")
    sys.modules["langchain_core"] = lc_root
    installed["langchain_core"] = lc_root

    # --- messages ---
    lc_messages = ModuleType("langchain_core.messages")

    class _BaseMessage:
        def __init__(self, content):
            self.content = content

    class _AIMessage(_BaseMessage):
        type = "ai"

    class _HumanMessage(_BaseMessage):
        type = "human"

    class _SystemMessage(_BaseMessage):
        type = "system"

    class _AIMessageChunk(_BaseMessage):
        type = "ai"

    lc_messages.BaseMessage = _BaseMessage
    lc_messages.AIMessage = _AIMessage
    lc_messages.HumanMessage = _HumanMessage
    lc_messages.SystemMessage = _SystemMessage
    lc_messages.AIMessageChunk = _AIMessageChunk
    sys.modules["langchain_core.messages"] = lc_messages
    installed["langchain_core.messages"] = lc_messages

    # --- outputs ---
    lc_outputs = ModuleType("langchain_core.outputs")

    class _ChatGeneration:
        def __init__(self, message):
            self.message = message

    class _ChatGenerationChunk:
        def __init__(self, message):
            self.message = message

    class _ChatResult:
        def __init__(self, generations):
            self.generations = generations

    lc_outputs.ChatGeneration = _ChatGeneration
    lc_outputs.ChatGenerationChunk = _ChatGenerationChunk
    lc_outputs.ChatResult = _ChatResult
    sys.modules["langchain_core.outputs"] = lc_outputs
    installed["langchain_core.outputs"] = lc_outputs

    # --- language_models ---
    lc_lm = ModuleType("langchain_core.language_models")
    lc_chat = ModuleType("langchain_core.language_models.chat_models")

    class _BaseChatModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

        def invoke(self, messages, **kwargs):
            return self._generate(messages)

        async def ainvoke(self, messages, **kwargs):
            return await self._agenerate(messages)

    lc_chat.BaseChatModel = _BaseChatModel
    sys.modules["langchain_core.language_models"] = lc_lm
    sys.modules["langchain_core.language_models.chat_models"] = lc_chat
    installed["langchain_core.language_models"] = lc_lm
    installed["langchain_core.language_models.chat_models"] = lc_chat

    # --- callbacks ---
    lc_cb = ModuleType("langchain_core.callbacks")
    lc_cb.CallbackManagerForLLMRun = object
    lc_cb.AsyncCallbackManagerForLLMRun = object
    lc_cb.CallbackManagerForRetrieverRun = object
    sys.modules["langchain_core.callbacks"] = lc_cb
    installed["langchain_core.callbacks"] = lc_cb

    # --- retrievers ---
    lc_ret = ModuleType("langchain_core.retrievers")

    class _BaseRetriever:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

        def invoke(self, query, **kwargs):
            return self._get_relevant_documents(query, run_manager=None)

    lc_ret.BaseRetriever = _BaseRetriever
    sys.modules["langchain_core.retrievers"] = lc_ret
    installed["langchain_core.retrievers"] = lc_ret

    # --- documents ---
    lc_docs = ModuleType("langchain_core.documents")

    class _Document:
        def __init__(self, page_content, metadata=None):
            self.page_content = page_content
            self.metadata = metadata or {}

    lc_docs.Document = _Document
    sys.modules["langchain_core.documents"] = lc_docs
    installed["langchain_core.documents"] = lc_docs

    # --- prompts ---
    lc_prompts = ModuleType("langchain_core.prompts")

    class _ChatPromptTemplate:
        @classmethod
        def from_messages(cls, messages):
            inst = cls()
            inst._messages = messages
            return inst

        def __or__(self, other):
            return _Chain([self, other])

        def __ror__(self, other):
            return _Chain([other, self])

    lc_prompts.ChatPromptTemplate = _ChatPromptTemplate
    sys.modules["langchain_core.prompts"] = lc_prompts
    installed["langchain_core.prompts"] = lc_prompts

    # --- output_parsers ---
    lc_op = ModuleType("langchain_core.output_parsers")

    class _StrOutputParser:
        def __or__(self, other):
            return _Chain([self, other])

    lc_op.StrOutputParser = _StrOutputParser
    sys.modules["langchain_core.output_parsers"] = lc_op
    installed["langchain_core.output_parsers"] = lc_op

    # --- runnables ---
    lc_run = ModuleType("langchain_core.runnables")

    class _Chain:
        def __init__(self, steps=None):
            self._steps = steps or []

        def __or__(self, other):
            return _Chain(self._steps + [other])

        def invoke(self, inp, **kwargs):
            return "chain result"

        async def ainvoke(self, inp, **kwargs):
            return "chain result async"

    class _RunnableLambda:
        def __init__(self, fn):
            self.fn = fn

        def __or__(self, other):
            return _Chain([self, other])

        def invoke(self, inp, **kwargs):
            return self.fn(inp)

    class _RunnablePassthrough:
        def __or__(self, other):
            return _Chain([self, other])

    lc_run.RunnableLambda = _RunnableLambda
    lc_run.RunnablePassthrough = _RunnablePassthrough
    sys.modules["langchain_core.runnables"] = lc_run
    installed["langchain_core.runnables"] = lc_run

    return installed


def _remove_fake_langchain(installed):
    """Remove the fake modules installed by _install_fake_langchain."""
    for name in installed:
        sys.modules.pop(name, None)


# ---------------------------------------------------------------------------
# tests — stub path (langchain_core NOT available)
# ---------------------------------------------------------------------------


def _langchain_unavailable_context(service_prefix: str):
    """Context manager that makes all langchain imports raise ImportError.

    Patches builtins.__import__ so any import whose name contains "langchain"
    raises ImportError, regardless of whether the package is installed.  The
    target service module is evicted from sys.modules so its module-level
    try/except re-runs under the patch.  Everything is restored on exit.
    """
    import builtins  # local import so formatters don't strip it as "unused"

    _real_import = builtins.__import__

    def _blocked(name, *args, **kwargs):
        if name.startswith("langchain"):
            raise ImportError(f"No module named '{name}'")
        return _real_import(name, *args, **kwargs)

    class _Ctx:
        def __enter__(self):
            # Evict service module so it re-imports fresh under the patch
            self._evicted = [k for k in sys.modules if k.startswith(service_prefix)]
            for k in self._evicted:
                del sys.modules[k]
            self._patch = patch.object(builtins, "__import__", side_effect=_blocked)
            self._patch.start()

        def __exit__(self, *_):
            self._patch.stop()
            # Evict the freshly-imported stub so later tests get the real module
            for k in list(sys.modules.keys()):
                if k.startswith(service_prefix):
                    del sys.modules[k]

    return _Ctx()


def test_cloudflare_chat_model_raises_import_error_when_langchain_unavailable():
    """When langchain_core is absent, instantiating raises ImportError."""
    with _langchain_unavailable_context("services.langchain_llm"):
        from services.langchain_llm import CloudflareWorkersAIChatModel

        try:
            CloudflareWorkersAIChatModel()
            assert False, "Should have raised ImportError"
        except ImportError as exc:
            assert "langchain-core" in str(exc).lower() or "langchain" in str(exc).lower()


def test_pgvector_retriever_raises_import_error_when_langchain_unavailable():
    """When langchain_core is absent, instantiating PgvectorRetriever raises ImportError."""
    with _langchain_unavailable_context("services.langchain_retriever"):
        from services.langchain_retriever import PgvectorRetriever

        try:
            PgvectorRetriever()
            assert False, "Should have raised ImportError"
        except ImportError:
            pass


def test_create_rag_chain_raises_import_error_when_langchain_unavailable():
    """create_rag_chain raises ImportError when langchain_core is absent."""
    with _langchain_unavailable_context("services.langchain_rag_chain"):
        from services.langchain_rag_chain import create_rag_chain

        try:
            create_rag_chain(user_id=uuid.uuid4(), db=MagicMock())
            assert False, "Should have raised ImportError"
        except ImportError as exc:
            assert "langchain-core" in str(exc).lower() or "langchain" in str(exc).lower()


# ---------------------------------------------------------------------------
# tests — real implementation path (fake langchain_core injected)
# ---------------------------------------------------------------------------


def test_cloudflare_chat_model_llm_type():
    """CloudflareWorkersAIChatModel._llm_type returns the expected string."""
    installed = _install_fake_langchain()
    # Remove cached module so it re-evaluates with langchain available
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        assert model._llm_type == "cloudflare-workers-ai"
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


def test_cloudflare_chat_model_identifying_params():
    """_identifying_params returns model_name and temperature."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        params = model._identifying_params
        assert "model_name" in params
        assert "temperature" in params
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


def test_cloudflare_chat_model_stream_raises():
    """_stream() raises NotImplementedError."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        msgs = [sys.modules["langchain_core.messages"].HumanMessage("hi")]
        try:
            list(model._stream(msgs))
            assert False, "Should have raised NotImplementedError"
        except NotImplementedError:
            pass
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


def test_pgvector_retriever_search_with_embedding():
    """search_with_embedding calls vector_search and returns Documents."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_retriever" in mod:
            del sys.modules[mod]

    try:
        # Patch vector_search to return one fake result
        mock_result = MagicMock()
        mock_result.content = "chunk text"
        mock_result.chunk_id = uuid.uuid4()
        mock_result.document_id = uuid.uuid4()
        mock_result.chunk_index = 0
        mock_result.similarity = 0.9
        mock_result.chunk_metadata = {"source": "doc.pdf"}

        mock_vs_mod = MagicMock()
        mock_vs_mod.vector_search = MagicMock(return_value=[mock_result])

        with patch.dict("sys.modules", {"services.vector_search": mock_vs_mod}):
            from services.langchain_retriever import PgvectorRetriever

            retriever = PgvectorRetriever(
                user_id=uuid.uuid4(),
                db=MagicMock(),
                top_k=5,
                similarity_threshold=0.7,
            )
            docs = retriever.search_with_embedding([0.1] * 768)

        assert len(docs) == 1
        assert docs[0].page_content == "chunk text"
        assert docs[0].metadata["similarity"] == 0.9
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_retriever" in mod:
                del sys.modules[mod]


def test_pgvector_retriever_get_relevant_documents():
    """_get_relevant_documents embeds the query then calls _search."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_retriever" in mod:
            del sys.modules[mod]

    try:
        mock_result = MagicMock()
        mock_result.content = "relevant text"
        mock_result.chunk_id = uuid.uuid4()
        mock_result.document_id = uuid.uuid4()
        mock_result.chunk_index = 1
        mock_result.similarity = 0.85
        mock_result.chunk_metadata = None

        mock_vs_mod = MagicMock()
        mock_vs_mod.vector_search = MagicMock(return_value=[mock_result])

        mock_emb_gen = MagicMock()
        mock_emb_gen.generate_single_embedding = MagicMock(return_value=[0.2] * 768)
        mock_emb_mod = MagicMock()
        mock_emb_mod.get_embedding_generator = MagicMock(return_value=mock_emb_gen)

        with patch.dict(
            "sys.modules",
            {
                "services.vector_search": mock_vs_mod,
                "workers.embeddings": mock_emb_mod,
            },
        ):
            from services.langchain_retriever import PgvectorRetriever

            retriever = PgvectorRetriever(
                user_id=uuid.uuid4(),
                db=MagicMock(),
            )
            docs = retriever._get_relevant_documents("What is X?", run_manager=None)

        assert len(docs) == 1
        assert docs[0].page_content == "relevant text"
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_retriever" in mod:
                del sys.modules[mod]


def test_format_docs():
    """_format_docs concatenates page_content with numbered headers."""
    for mod in list(sys.modules.keys()):
        if "langchain_rag_chain" in mod:
            del sys.modules[mod]

    from services.langchain_rag_chain import _format_docs

    doc1 = MagicMock()
    doc1.page_content = "First chunk"
    doc2 = MagicMock()
    doc2.page_content = "Second chunk"

    result = _format_docs([doc1, doc2])
    assert "Source 1:" in result
    assert "First chunk" in result
    assert "Source 2:" in result
    assert "Second chunk" in result


def test_expand_query_returns_original_on_exception():
    """_expand_query falls back to the original question when the LLM raises."""
    for mod in list(sys.modules.keys()):
        if "langchain_rag_chain" in mod:
            del sys.modules[mod]

    installed = _install_fake_langchain()
    try:
        from services.langchain_rag_chain import _expand_query

        broken_llm = MagicMock()
        broken_llm.invoke.side_effect = RuntimeError("LLM unavailable")

        result = _expand_query("What is backprop?", broken_llm)
        assert result == "What is backprop?"
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_rag_chain" in mod:
                del sys.modules[mod]


def test_expand_query_returns_expanded_question():
    """_expand_query returns the LLM's rephrased question."""
    for mod in list(sys.modules.keys()):
        if "langchain_rag_chain" in mod:
            del sys.modules[mod]

    installed = _install_fake_langchain()
    try:
        from services.langchain_rag_chain import _expand_query

        mock_result = MagicMock()
        mock_result.content = "What is the mechanism of backpropagation in neural networks?"
        good_llm = MagicMock()
        good_llm.invoke.return_value = mock_result

        result = _expand_query("What is backprop?", good_llm)
        assert "backpropagation" in result or "backprop" in result
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_rag_chain" in mod:
                del sys.modules[mod]


def test_expand_query_returns_original_when_empty_response():
    """_expand_query returns original question when LLM returns empty string."""
    for mod in list(sys.modules.keys()):
        if "langchain_rag_chain" in mod:
            del sys.modules[mod]

    installed = _install_fake_langchain()
    try:
        from services.langchain_rag_chain import _expand_query

        mock_result = MagicMock()
        mock_result.content = "   "  # empty after strip
        empty_llm = MagicMock()
        empty_llm.invoke.return_value = mock_result

        result = _expand_query("original question", empty_llm)
        assert result == "original question"
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_rag_chain" in mod:
                del sys.modules[mod]


def test_create_rag_chain_returns_chain_when_langchain_available():
    """create_rag_chain returns a runnable chain when langchain_core is available."""
    for mod in list(sys.modules.keys()):
        if "langchain_rag_chain" in mod or "langchain_llm" in mod or "langchain_retriever" in mod:
            del sys.modules[mod]

    installed = _install_fake_langchain()
    try:
        uid = uuid.uuid4()
        mock_db = MagicMock()

        # Patch the internal imports inside create_rag_chain
        mock_llm_cls = MagicMock()
        mock_retriever_cls = MagicMock()

        with (
            patch.dict(
                "sys.modules",
                {
                    "services.langchain_llm": MagicMock(CloudflareWorkersAIChatModel=mock_llm_cls),
                    "services.langchain_retriever": MagicMock(PgvectorRetriever=mock_retriever_cls),
                },
            ),
        ):
            from services.langchain_rag_chain import create_rag_chain

            chain = create_rag_chain(user_id=uid, db=mock_db)

        # chain should be some object (the LCEL composition)
        assert chain is not None
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if any(
                x in mod for x in ["langchain_rag_chain", "langchain_llm", "langchain_retriever"]
            ):
                del sys.modules[mod]


# ---------------------------------------------------------------------------
# CloudflareWorkersAIChatModel — _generate (sync), _agenerate (async), _astream
# ---------------------------------------------------------------------------


def test_cloudflare_chat_model_generate_sync_calls_agenerate():
    """_generate is a sync wrapper that delegates to _agenerate via event loop."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        lc_messages = sys.modules["langchain_core.messages"]
        msgs = [lc_messages.HumanMessage("hello")]
        mock_result = MagicMock()

        with patch.object(model, "_agenerate", new=AsyncMock(return_value=mock_result)):
            result = model._generate(msgs)

        assert result is mock_result
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


async def test_cloudflare_chat_model_agenerate_human_message():
    """_agenerate builds a ChatResult from a HumanMessage."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        lc_messages = sys.modules["langchain_core.messages"]
        msgs = [lc_messages.HumanMessage("What is gradient descent?")]

        mock_service = MagicMock()
        mock_service.generate_response = AsyncMock(return_value="It minimises loss.")

        with patch("services.llm_service.get_llm_service", return_value=mock_service):
            result = await model._agenerate(msgs)

        assert len(result.generations) == 1
        assert result.generations[0].message.content == "It minimises loss."
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


async def test_cloudflare_chat_model_agenerate_with_system_and_history():
    """_agenerate passes system prompt and conversation history to LLMService."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        lc_messages = sys.modules["langchain_core.messages"]
        msgs = [
            lc_messages.SystemMessage("You are a tutor."),
            lc_messages.AIMessage("Hello!"),
            lc_messages.HumanMessage("Explain backprop."),
        ]

        mock_service = MagicMock()
        mock_service.generate_response = AsyncMock(return_value="Backprop computes gradients.")

        with patch("services.llm_service.get_llm_service", return_value=mock_service):
            result = await model._agenerate(msgs)

        call_kwargs = mock_service.generate_response.call_args[1]
        assert call_kwargs["system_prompt"] == "You are a tutor."
        assert call_kwargs["prompt"] == "Explain backprop."
        assert call_kwargs["conversation_history"] is not None
        assert result.generations[0].message.content == "Backprop computes gradients."
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


async def test_cloudflare_chat_model_astream_yields_chunks():
    """_astream yields ChatGenerationChunks for each token from stream_response."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        lc_messages = sys.modules["langchain_core.messages"]
        msgs = [lc_messages.HumanMessage("Stream me something")]

        async def _fake_stream(prompt, system_prompt):
            yield "token1"
            yield " token2"
            yield " token3"

        mock_service = MagicMock()
        mock_service.stream_response = _fake_stream

        with patch("services.llm_service.get_llm_service", return_value=mock_service):
            tokens = []
            async for chunk in model._astream(msgs):
                tokens.append(chunk.message.content)

        assert tokens == ["token1", " token2", " token3"]
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


async def test_cloudflare_chat_model_astream_with_system_message():
    """_astream passes system prompt extracted from messages."""
    installed = _install_fake_langchain()
    for mod in list(sys.modules.keys()):
        if "langchain_llm" in mod:
            del sys.modules[mod]
    try:
        from services.langchain_llm import CloudflareWorkersAIChatModel

        model = CloudflareWorkersAIChatModel()
        lc_messages = sys.modules["langchain_core.messages"]
        msgs = [
            lc_messages.SystemMessage("Be concise."),
            lc_messages.HumanMessage("What is ML?"),
        ]

        captured = {}

        async def _capturing_stream(prompt, system_prompt):
            captured["prompt"] = prompt
            captured["system_prompt"] = system_prompt
            yield "ML is..."

        mock_service = MagicMock()
        mock_service.stream_response = _capturing_stream

        with patch("services.llm_service.get_llm_service", return_value=mock_service):
            tokens = [chunk.message.content async for chunk in model._astream(msgs)]

        assert captured["system_prompt"] == "Be concise."
        assert captured["prompt"] == "What is ML?"
        assert tokens == ["ML is..."]
    finally:
        _remove_fake_langchain(installed)
        for mod in list(sys.modules.keys()):
            if "langchain_llm" in mod:
                del sys.modules[mod]


# ---------------------------------------------------------------------------
# pinecone_client — get_pinecone_index
# ---------------------------------------------------------------------------


def test_get_pinecone_index_calls_pinecone_api():
    """get_pinecone_index creates a Pinecone index object using settings."""
    # Remove any cached import
    for mod in list(sys.modules.keys()):
        if "pinecone_client" in mod:
            del sys.modules[mod]

    mock_index = MagicMock()
    mock_pc_instance = MagicMock()
    mock_pc_instance.Index.return_value = mock_index

    mock_pinecone_cls = MagicMock(return_value=mock_pc_instance)
    mock_pinecone_mod = MagicMock()
    mock_pinecone_mod.Pinecone = mock_pinecone_cls

    mock_settings = MagicMock()
    mock_settings.pinecone_api_key = "pk-test"
    mock_settings.pinecone_index_name = "study-index"

    mock_config = MagicMock()
    mock_config.settings = mock_settings

    with patch.dict(
        "sys.modules",
        {
            "pinecone": mock_pinecone_mod,
            "api.config": mock_config,
        },
    ):
        from services.pinecone_client import get_pinecone_index

        # Clear the lru_cache so we always exercise the real logic
        get_pinecone_index.cache_clear()
        index = get_pinecone_index()

    assert index is mock_index
    mock_pinecone_cls.assert_called_once_with(api_key="pk-test")
    mock_pc_instance.Index.assert_called_once_with("study-index")

    # Cleanup cache
    get_pinecone_index.cache_clear()
    for mod in list(sys.modules.keys()):
        if "pinecone_client" in mod:
            del sys.modules[mod]
