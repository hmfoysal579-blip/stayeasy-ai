"""Word-boundary-aware text chunking (Phase 6.3).

Chunk target: 1500 characters. Overlap: 200 characters.
Hard-cut fallback for pathological cases (huge words) up to 2× target.
No tokenizer dependency.
"""
from typing import List


DEFAULT_CHUNK_SIZE = 1500
DEFAULT_CHUNK_OVERLAP = 200


def chunk_text(
    text: str,
    size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """Split text into deterministic word-boundary-aware chunks.

    - Deterministic: same input always produces same output.
    - Preserves all characters across chunks except overlap duplicates.
    - Extends to word boundary when possible (up to hard_cap = 2*size).
    - Falls back to hard cut for pathological words > hard_cap.

    Raises ValueError if overlap >= size (would loop infinitely).
    """
    if overlap >= size:
        raise ValueError("overlap must be < size")

    text = text.strip()
    if not text:
        return []

    n = len(text)
    chunks: List[str] = []
    start = 0
    while start < n:
        end = min(start + size, n)
        # Extend to word boundary
        if end < n:
            hard_cap = min(start + size * 2, n)
            while end < hard_cap and not text[end].isspace():
                end += 1
            # If we hit hard_cap without finding whitespace, cut at size
            if end == hard_cap and end < n and not text[end].isspace():
                end = start + size
        chunks.append(text[start:end])
        if end >= n:
            break
        next_start = end - overlap
        if next_start <= start:
            next_start = end  # prevent infinite loop
        start = next_start
    return chunks
