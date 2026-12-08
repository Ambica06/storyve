"""Extract chapters from a plain-text book, in the same shape as EPUB chapters.

Paragraphs are blocks separated by blank lines. A chapter starts at a short
block whose first line begins "CHAPTER", "BOOK" or "PART" followed by a
number or Roman numeral, unindented. That rule skips the indented lines of a
Gutenberg contents list. Text before the first chapter heading (title page,
contents) is dropped; a book with no headings becomes a single chapter.

Plain text has no HTML elements, so paragraphs have no `href` or
`css_selector`, and scenes from these books can't carry Readium locators.
"""

import re
from pathlib import Path

from src.ingestion.epub_chapters import Chapter, Paragraph
from src.preprocessing.cleaner import clean_gutenberg_text

_HEADING = re.compile(r"^(chapter|book|part)\s+([0-9]+|[ivxlcdm]+)\b", re.IGNORECASE)
# A heading block is its own line plus, at most, a title line or two.
_MAX_HEADING_LINES = 3
# Gutenberg's placeholders for pictures, e.g. "[Illustration]".
_ILLUSTRATION = re.compile(r"^\[illustration[^\]]*\]$", re.IGNORECASE)


def extract_txt_chapters(txt_path):
    """Return the chapters of the plain-text book at `txt_path`, in reading order."""
    text = clean_gutenberg_text(Path(txt_path).read_text(encoding="utf-8"))

    blocks = [block for block in re.split(r"\n\s*\n", text) if block.strip()]
    headings = [i for i, block in enumerate(blocks) if _is_heading(block)]

    if not headings:
        return _build_chapters([(Path(txt_path).stem, blocks)])

    sections = []
    for position, start in enumerate(headings):
        end = headings[position + 1] if position + 1 < len(headings) else len(blocks)
        title = " ".join(blocks[start].split())
        sections.append((title, blocks[start:end]))
    return _build_chapters(sections)


def _is_heading(block):
    lines = block.split("\n")
    first = lines[0]
    return (
        len(lines) <= _MAX_HEADING_LINES
        and not first[:1].isspace()
        and _HEADING.match(first.strip()) is not None
    )


def _build_chapters(sections):
    chapters = []
    for title, blocks in sections:
        texts = [" ".join(block.split()) for block in blocks]
        texts = [text for text in texts if text and not _ILLUSTRATION.match(text)]
        if not texts:
            continue
        chapters.append(
            Chapter(
                index=len(chapters),
                title=title,
                href=None,
                depth=0,
                paragraphs=[
                    Paragraph(index=i, href=None, css_selector=None, text=text)
                    for i, text in enumerate(texts)
                ],
            )
        )
    return chapters
