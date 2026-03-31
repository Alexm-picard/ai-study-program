"""LangChain BaseChatModel wrapper around Cloudflare Workers AI (LLMService).

Wrapping the existing LLMService in LangChain's chat model interface gives two
things:
1. Provider abstraction — swap to AWS Bedrock, OpenAI, or any other LangChain-
   supported LLM without rewriting the RAG chain.
2. LCEL compatibility — the wrapped model can be dropped directly into LangChain
   Expression Language (LCEL) chains, enabling composability with LangChain
   retrievers, prompts, and output parsers.

Usage::

    from services.langchain_llm import CloudflareWorkersAIChatModel
    llm = CloudflareWorkersAIChatModel()
    response = await llm.ainvoke([HumanMessage(content="What is ML?")])
"""

import logging
from typing import Any, AsyncIterator, Dict, Iterator, List, Optional

logger = logging.getLogger(__name__)

try:
    from langchain_core.callbacks import CallbackManagerForLLMRun, AsyncCallbackManagerForLLMRun
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage, BaseMessage
    from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

    _LANGCHAIN_AVAILABLE = True
except ImportError:
    _LANGCHAIN_AVAILABLE = False
    BaseChatModel = object  # type: ignore[misc,assignment]


if _LANGCHAIN_AVAILABLE:

    class CloudflareWorkersAIChatModel(BaseChatModel):
        """LangChain chat model backed by Cloudflare Workers AI via LLMService.

        All heavy lifting (auth, retries, SSE parsing) is delegated to the
        existing singleton ``LLMService``.  This class only adapts the
        LangChain message format to the LLMService interface.
        """

        model_name: str = "@cf/meta/llama-3.1-8b-instruct"
        temperature: float = 0.7
        max_tokens: int = 500

        # pydantic v2 config — arbitrary types (LLMService) are not used in
        # field types here but the class needs to be serialisable by pydantic.
        class Config:
            arbitrary_types_allowed = True

        def _generate(
            self,
            messages: List[BaseMessage],
            stop: Optional[List[str]] = None,
            run_manager: Optional[CallbackManagerForLLMRun] = None,
            **kwargs: Any,
        ) -> ChatResult:
            """Sync generation — runs the async method in a new event loop."""
            import asyncio

            return asyncio.get_event_loop().run_until_complete(
                self._agenerate(messages, stop=stop, run_manager=None, **kwargs)
            )

        async def _agenerate(
            self,
            messages: List[BaseMessage],
            stop: Optional[List[str]] = None,
            run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
            **kwargs: Any,
        ) -> ChatResult:
            """Async generation delegated to the LLMService singleton."""
            from services.llm_service import get_llm_service

            llm_service = get_llm_service()

            # Extract system prompt and user prompt from the message list
            system_prompt = ""
            user_prompt = ""
            history: List[Dict[str, str]] = []

            for msg in messages:
                role = msg.type  # "system", "human", "ai"
                content = str(msg.content)
                if role == "system":
                    system_prompt = content
                elif role == "human":
                    user_prompt = content
                elif role == "ai":
                    history.append({"role": "assistant", "content": content})

            text = await llm_service.generate_response(
                prompt=user_prompt,
                system_prompt=system_prompt,
                conversation_history=history or None,
            )
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

        def _stream(
            self,
            messages: List[BaseMessage],
            stop: Optional[List[str]] = None,
            run_manager: Optional[CallbackManagerForLLMRun] = None,
            **kwargs: Any,
        ) -> Iterator[ChatGenerationChunk]:
            """Sync streaming — not supported; raises NotImplementedError."""
            raise NotImplementedError(
                "Use astream() for streaming with CloudflareWorkersAIChatModel"
            )

        async def _astream(
            self,
            messages: List[BaseMessage],
            stop: Optional[List[str]] = None,
            run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
            **kwargs: Any,
        ) -> AsyncIterator[ChatGenerationChunk]:
            """Async token-by-token streaming via Cloudflare SSE."""
            from langchain_core.messages import AIMessageChunk

            from services.llm_service import get_llm_service

            llm_service = get_llm_service()

            system_prompt = ""
            user_prompt = ""
            for msg in messages:
                if msg.type == "system":
                    system_prompt = str(msg.content)
                elif msg.type == "human":
                    user_prompt = str(msg.content)

            async for token in llm_service.stream_response(
                prompt=user_prompt, system_prompt=system_prompt
            ):
                yield ChatGenerationChunk(message=AIMessageChunk(content=token))

        @property
        def _llm_type(self) -> str:
            return "cloudflare-workers-ai"

        @property
        def _identifying_params(self) -> Dict[str, Any]:
            return {"model_name": self.model_name, "temperature": self.temperature}

else:

    class CloudflareWorkersAIChatModel:  # type: ignore[no-redef]
        """Stub when langchain-core is not installed."""

        def __init__(self, **kwargs: Any) -> None:
            raise ImportError(
                "langchain-core is required. Install it with: pip install langchain-core>=0.3.0"
            )
