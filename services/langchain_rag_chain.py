"""LangChain LCEL RAG chain — query expansion → retrieval → generation.

Composes the CloudflareWorkersAIChatModel and PgvectorRetriever using LangChain
Expression Language (LCEL) to produce a fully declarative RAG pipeline.

The chain supports:
- **Query expansion**: rephrase the user query for better semantic retrieval
- **pgvector retrieval**: cosine-similarity search scoped to the user's chunks
- **Prompt construction**: inject retrieved context into the system message
- **Cloudflare Workers AI generation**: free-tier LLM, swappable via LangChain

Usage::

    from services.langchain_rag_chain import create_rag_chain
    from uuid import UUID

    chain = create_rag_chain(user_id=uid, db=db)
    answer = await chain.ainvoke("What is backpropagation?")

The chain keeps the same answer contract as RAGQueryEngine so callers can
switch between the two without API changes.
"""

import logging
from typing import Any
from uuid import UUID

logger = logging.getLogger(__name__)

try:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_core.runnables import RunnableLambda, RunnablePassthrough

    _LANGCHAIN_AVAILABLE = True
except ImportError:
    _LANGCHAIN_AVAILABLE = False


def _format_docs(docs: list) -> str:
    """Concatenate Document page_content blocks into a numbered context string."""
    return "".join(f"Source {i + 1}:\n{doc.page_content}\n\n" for i, doc in enumerate(docs))


def _expand_query(question: str, llm: Any) -> str:
    """Rephrase the user question to improve semantic retrieval accuracy.

    Adds synonyms and rephrasing that may better match chunk content.  Falls
    back to the original question on any LLM failure.
    """
    try:
        system = (
            "You are a query expansion assistant. Rephrase the user's question "
            "to maximise semantic search recall. Output ONLY the rephrased question "
            "with no explanation."
        )
        from langchain_core.messages import HumanMessage, SystemMessage

        messages = [SystemMessage(content=system), HumanMessage(content=question)]
        result = llm.invoke(messages)
        expanded = str(result.content).strip()
        return expanded if expanded else question
    except Exception:
        return question


def create_rag_chain(
    user_id: UUID,
    db: Any,
    top_k: int = 10,
    similarity_threshold: float = 0.7,
    document_id: Any = None,
    system_instruction: str = (
        "You are a helpful tutor. Answer the student's question using only the "
        "provided context. If the context is insufficient, say so — never fabricate."
    ),
) -> Any:
    """Build and return an LCEL RAG chain for the given user session.

    The returned chain accepts a question string and returns an answer string.
    Internally it:
    1. Expands the query for better recall
    2. Retrieves relevant chunks from pgvector
    3. Injects context into the prompt
    4. Generates a response via Cloudflare Workers AI

    Args:
        user_id: Authenticated user's UUID — used for data isolation in pgvector.
        db: Active SQLAlchemy session.
        top_k: Number of chunks to retrieve.
        similarity_threshold: Minimum cosine similarity score.
        document_id: Optional UUID to scope retrieval to one document.
        system_instruction: System prompt to prepend (override for tutoring modes).

    Returns:
        LCEL Runnable chain. Call ``.invoke(question)`` or ``.ainvoke(question)``.

    Raises:
        ImportError: If langchain-core is not installed.
    """
    if not _LANGCHAIN_AVAILABLE:
        raise ImportError(
            "langchain-core is required. Install it with: "
            "pip install langchain-core>=0.3.0 langchain>=0.3.0"
        )

    from services.langchain_llm import CloudflareWorkersAIChatModel
    from services.langchain_retriever import PgvectorRetriever

    llm = CloudflareWorkersAIChatModel()
    retriever = PgvectorRetriever(
        user_id=user_id,
        db=db,
        top_k=top_k,
        similarity_threshold=similarity_threshold,
        document_id=document_id,
    )

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", system_instruction + "\n\nContext from student's notes:\n{context}"),
            ("human", "{question}"),
        ]
    )

    # LCEL chain: expand query → retrieve → format → prompt → LLM → parse
    chain = (
        {
            "context": RunnableLambda(
                lambda q: _format_docs(retriever.invoke(_expand_query(q, llm)))
            ),
            "question": RunnablePassthrough(),
        }
        | prompt
        | llm
        | StrOutputParser()
    )

    return chain
