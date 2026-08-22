from app.services.chunking_service import chunk_text, count_tokens


def test_empty_text_returns_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n\n  ") == []


def test_short_text_returns_single_chunk():
    text = "This is a short paragraph. It should fit in one chunk easily."
    chunks = chunk_text(text, chunk_size_tokens=200, overlap_tokens=20)
    assert len(chunks) == 1
    assert chunks[0] == text


def test_long_text_splits_into_multiple_chunks():
    paragraph = "This is a sentence about knowledge management. " * 50
    chunks = chunk_text(paragraph, chunk_size_tokens=100, overlap_tokens=20)
    assert len(chunks) > 1
    for c in chunks:
        # allow some slack since a single oversized sentence isn't force-cut
        assert count_tokens(c) <= 150


def test_chunks_have_overlap():
    paragraph = " ".join(f"Sentence number {i} about the topic." for i in range(40))
    chunks = chunk_text(paragraph, chunk_size_tokens=60, overlap_tokens=20)
    assert len(chunks) > 1
    # the tail of chunk[0] should share some words with the head of chunk[1]
    tail_words = set(chunks[0].split()[-5:])
    head_words = set(chunks[1].split()[:15])
    assert tail_words & head_words
