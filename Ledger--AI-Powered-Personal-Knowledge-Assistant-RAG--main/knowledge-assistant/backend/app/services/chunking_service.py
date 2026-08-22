"""
Chunking service: splits raw document text into overlapping, token-bounded
chunks suitable for embedding.

We use a recursive splitter (paragraph -> sentence -> hard token cut) rather
than naive fixed-size splitting, so chunks stay semantically coherent where
possible instead of cutting mid-sentence.
"""
import re

import tiktoken

from app.core.config import settings

# cl100k_base is a reasonable general-purpose tokenizer for length estimation
# even though we're not necessarily calling an OpenAI model for generation.
_encoding = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(_encoding.encode(text))


def _split_into_paragraphs(text: str) -> list[str]:
    paragraphs = re.split(r"\n\s*\n", text)
    return [p.strip() for p in paragraphs if p.strip()]


def _split_into_sentences(paragraph: str) -> list[str]:
    # Lightweight sentence splitter — good enough for chunk boundaries;
    # not meant to be a full NLP sentence tokenizer.
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    return [s.strip() for s in sentences if s.strip()]


def chunk_text(
    text: str,
    chunk_size_tokens: int = settings.CHUNK_SIZE_TOKENS,
    overlap_tokens: int = settings.CHUNK_OVERLAP_TOKENS,
) -> list[str]:
    """
    Returns a list of chunk strings. Each chunk is <= chunk_size_tokens tokens
    (best-effort; a single oversized sentence may exceed it slightly rather
    than being destructively cut mid-word). Adjacent chunks overlap by
    roughly `overlap_tokens` tokens of trailing context, which helps
    retrieval when a relevant fact sits right at a chunk boundary.
    """
    if not text or not text.strip():
        return []

    units: list[str] = []
    for para in _split_into_paragraphs(text):
        if count_tokens(para) <= chunk_size_tokens:
            units.append(para)
        else:
            units.extend(_split_into_sentences(para))

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for unit in units:
        unit_tokens = count_tokens(unit)

        if current_tokens + unit_tokens > chunk_size_tokens and current:
            chunks.append(" ".join(current))
            # build overlap: keep trailing units whose combined token count <= overlap_tokens
            overlap: list[str] = []
            overlap_count = 0
            for prev_unit in reversed(current):
                t = count_tokens(prev_unit)
                if overlap_count + t > overlap_tokens:
                    break
                overlap.insert(0, prev_unit)
                overlap_count += t
            current = overlap
            current_tokens = overlap_count

        current.append(unit)
        current_tokens += unit_tokens

    if current:
        chunks.append(" ".join(current))

    return chunks
