"""
LLM service: wraps the Anthropic Messages API for both plain generation and
streaming, with a prompt template that grounds answers in retrieved context
and asks the model to cite sources by chunk index.
"""
from collections.abc import AsyncIterator

from anthropic import AsyncAnthropic

from app.core.config import settings

_client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """You are a personal knowledge assistant. You answer questions using ONLY the \
provided context excerpts from the user's own documents (emails, notes, files, etc).

Rules:
- If the context does not contain enough information to answer, say so plainly. Do not make things up.
- Every factual claim must be traceable to a context excerpt. Refer to excerpts by their [N] number.
- Be concise. Prefer direct answers over restating the question.
- If multiple excerpts conflict, point out the discrepancy rather than silently picking one.
"""


def build_context_block(chunks: list[dict]) -> str:
    """chunks: list of {index, title, content} in final ranked order."""
    parts = []
    for c in chunks:
        parts.append(f"[{c['index']}] Source: {c['title']}\n{c['content']}")
    return "\n\n---\n\n".join(parts)


def build_user_prompt(query: str, context_block: str, history: list[dict] | None = None) -> str:
    history_block = ""
    if history:
        history_lines = [f"{m['role'].upper()}: {m['content']}" for m in history[-6:]]  # last 3 turns
        history_block = "Conversation so far:\n" + "\n".join(history_lines) + "\n\n"

    return (
        f"{history_block}"
        f"Context excerpts:\n\n{context_block}\n\n"
        f"Question: {query}\n\n"
        f"Answer using only the context above, citing excerpts as [N]."
    )


class LLMService:
    async def generate(self, query: str, chunks: list[dict], history: list[dict] | None = None) -> str:
        context_block = build_context_block(chunks)
        user_prompt = build_user_prompt(query, context_block, history)

        response = await _client.messages.create(
            model=settings.LLM_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return "".join(block.text for block in response.content if block.type == "text")

    async def generate_stream(self, query: str, chunks: list[dict], history: list[dict] | None = None) -> AsyncIterator[str]:
        context_block = build_context_block(chunks)
        user_prompt = build_user_prompt(query, context_block, history)

        async with _client.messages.stream(
            model=settings.LLM_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def rewrite_query(self, query: str, history: list[dict] | None = None) -> str:
        """
        Query rewriting: expands follow-up questions ("what about last year?")
        into standalone queries using conversation history, so retrieval doesn't
        miss context that only exists in prior turns.
        """
        if not history:
            return query

        history_lines = [f"{m['role'].upper()}: {m['content']}" for m in history[-4:]]
        prompt = (
            "Given this conversation history and a follow-up question, rewrite the follow-up "
            "as a standalone question that contains all necessary context. Return ONLY the "
            "rewritten question, nothing else.\n\n"
            + "\n".join(history_lines)
            + f"\n\nFollow-up question: {query}\n\nStandalone question:"
        )
        response = await _client.messages.create(
            model=settings.LLM_MODEL,
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        return text.strip() or query


_llm_service_singleton: LLMService | None = None


def get_llm_service() -> LLMService:
    global _llm_service_singleton
    if _llm_service_singleton is None:
        _llm_service_singleton = LLMService()
    return _llm_service_singleton
