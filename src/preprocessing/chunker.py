import math

# Rough English average; the pipeline only needs an estimate, not exact counts.
TOKENS_PER_WORD = 1.3


def estimate_tokens(text):
    return math.ceil(len(text.split()) * TOKENS_PER_WORD)


def split_into_windows(paragraphs, max_tokens, overlap_paragraphs):
    """Group consecutive paragraphs into windows of about `max_tokens` each.

    Returns a list of `range`s of paragraph indexes. Windows only break
    between paragraphs, and each window after the first repeats the last
    `overlap_paragraphs` paragraphs of the previous one. A single paragraph
    longer than `max_tokens` gets a window of its own.
    """
    costs = [estimate_tokens(paragraph) for paragraph in paragraphs]
    windows = []
    start = 0

    while start < len(paragraphs):
        end = start
        tokens = 0
        while end < len(paragraphs) and (end == start or tokens + costs[end] <= max_tokens):
            tokens += costs[end]
            end += 1
        windows.append(range(start, end))

        if end >= len(paragraphs):
            break
        # Always move forward, even when a window is no longer than the overlap.
        start = max(end - overlap_paragraphs, start + 1)

    return windows
