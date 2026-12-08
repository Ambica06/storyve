"""Extract chapters from an EPUB file using only the standard library.

Chapters come from the book's table of contents (the EPUB 3 nav document,
or the EPUB 2 NCX as a fallback). Each chapter's text runs from where its
TOC entry points to, up to where the next entry starts, following the
spine (the book's reading order). A book with no usable TOC falls back to
one chapter per spine document.

Every paragraph keeps the file it came from and a CSS selector for its
element, so a passage can be located exactly in the book (Readium resolves
a locator's `cssSelector` and text quote to the range to highlight).
"""

from __future__ import annotations

import posixpath
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urldefrag

_CONTAINER_PATH = "META-INF/container.xml"
_NS = {
    "container": "urn:oasis:names:tc:opendocument:xmlns:container",
    "opf": "http://www.idpf.org/2007/opf",
    "ncx": "http://www.daisy.org/z3986/2005/ncx/",
}
_HTML_MEDIA_TYPES = {"application/xhtml+xml", "text/html"}

# Elements that start a new paragraph in the extracted text.
_BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
    "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section", "table",
    "td", "th", "tr", "ul",
}
# Elements whose text is never part of the book's prose.
_SKIPPED_TAGS = {"head", "script", "style", "title"}
# Elements that never have content or an end tag in HTML.
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


@dataclass
class Paragraph:
    index: int
    """Position within its chapter, starting at 0."""
    href: str | None
    """Path inside the EPUB of the document the paragraph is in (no #fragment). None for plain-text books."""
    css_selector: str | None
    """Selects the paragraph's element in that document. None for plain-text books."""
    text: str
    """Whitespace-collapsed text (non-breaking spaces become normal spaces)."""


@dataclass
class Chapter:
    index: int
    """Position in reading order, starting at 0."""
    title: str
    href: str | None
    """Path inside the EPUB where the chapter starts, with any #fragment. None for plain-text books."""
    depth: int
    """Nesting level in the TOC: 0 for top-level entries."""
    paragraphs: list[Paragraph]

    @property
    def text(self) -> str:
        """Plain text; paragraphs are separated by a blank line."""
        return "\n\n".join(paragraph.text for paragraph in self.paragraphs)


def extract_chapters(epub_path: str | Path) -> list[Chapter]:
    """Return the chapters of the EPUB at `epub_path`, in reading order.

    Chapters with no text (for example a "Part I" entry that points to the
    same place as its first chapter) are dropped.
    """
    with zipfile.ZipFile(epub_path) as archive:
        opf_path = _find_package_path(archive)
        package = _read_package(archive, opf_path)

        documents = [_read_document(archive, href) for href in package.spine]
        spine_index = {href: i for i, href in enumerate(package.spine)}

        toc = _read_nav_toc(archive, package.nav_href) if package.nav_href else []
        if not toc and package.ncx_href:
            toc = _read_ncx_toc(archive, package.ncx_href)

    starts = _chapter_starts(toc, documents, spine_index)
    if not starts:
        starts = [
            _Start(spine=i, paragraph=0, title=doc.title_guess(fallback=href), href=href, depth=0)
            for i, (href, doc) in enumerate(zip(package.spine, documents))
        ]

    chapters = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else None
        located = _paragraphs_between(documents, start, end)
        if not located:
            continue
        chapters.append(
            Chapter(
                index=len(chapters),
                title=start.title,
                href=start.href,
                depth=start.depth,
                paragraphs=[
                    Paragraph(index=i, href=package.spine[spine], css_selector=selector, text=text)
                    for i, (spine, selector, text) in enumerate(located)
                ],
            )
        )
    return chapters


# MARK: - Package (OPF)


@dataclass
class _Package:
    spine: list[str]
    nav_href: str | None
    ncx_href: str | None


def _find_package_path(archive: zipfile.ZipFile) -> str:
    container = ET.fromstring(archive.read(_CONTAINER_PATH))
    rootfile = container.find(".//container:rootfile", _NS)
    if rootfile is None or not rootfile.get("full-path"):
        raise ValueError("EPUB container.xml does not name a package document")
    return rootfile.get("full-path")


def _read_package(archive: zipfile.ZipFile, opf_path: str) -> _Package:
    package = ET.fromstring(archive.read(opf_path))
    base = posixpath.dirname(opf_path)

    manifest = {}
    nav_href = None
    for item in package.iterfind("opf:manifest/opf:item", _NS):
        href = _resolve(base, item.get("href", ""))
        manifest[item.get("id")] = (href, item.get("media-type", ""))
        if "nav" in item.get("properties", "").split():
            nav_href = href

    spine_element = package.find("opf:spine", _NS)
    if spine_element is None:
        raise ValueError("EPUB package has no spine")

    spine = []
    for itemref in spine_element.iterfind("opf:itemref", _NS):
        href, media_type = manifest.get(itemref.get("idref"), (None, None))
        # Non-linear items (covers, pop-up notes) sit outside the reading flow.
        if href and media_type in _HTML_MEDIA_TYPES and itemref.get("linear") != "no":
            spine.append(href)

    ncx_id = spine_element.get("toc")
    ncx_href = manifest[ncx_id][0] if ncx_id in manifest else None

    return _Package(spine=spine, nav_href=nav_href, ncx_href=ncx_href)


def _resolve(base: str, href: str) -> str:
    """Resolve a relative href against a directory inside the archive, keeping any #fragment."""
    path, fragment = urldefrag(href)
    resolved = posixpath.normpath(posixpath.join(base, unquote(path))) if path else base
    return f"{resolved}#{fragment}" if fragment else resolved


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


# MARK: - Table of contents


@dataclass
class _TocEntry:
    title: str
    href: str
    depth: int


class _NavParser(HTMLParser):
    """Collects the links of the `epub:type="toc"` nav in an EPUB 3 nav document."""

    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.entries: list[_TocEntry] = []
        self._nav_depth = 0  # >0 while inside the TOC nav
        self._list_depth = 0
        self._link_href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "nav":
            if self._nav_depth or "toc" in (attributes.get("epub:type") or "").split():
                self._nav_depth += 1
        elif self._nav_depth and tag == "ol":
            self._list_depth += 1
        elif self._nav_depth and tag == "a" and attributes.get("href"):
            self._link_href = attributes["href"]
            self._link_text = []

    def handle_endtag(self, tag):
        if tag == "nav" and self._nav_depth:
            self._nav_depth -= 1
        elif self._nav_depth and tag == "ol":
            self._list_depth -= 1
        elif tag == "a" and self._link_href is not None:
            title = " ".join("".join(self._link_text).split())
            self.entries.append(
                _TocEntry(
                    title=title,
                    href=_resolve(self.base, self._link_href),
                    depth=max(self._list_depth - 1, 0),
                )
            )
            self._link_href = None

    def handle_data(self, data):
        if self._link_href is not None:
            self._link_text.append(data)


def _read_nav_toc(archive: zipfile.ZipFile, nav_href: str) -> list[_TocEntry]:
    parser = _NavParser(base=posixpath.dirname(nav_href))
    parser.feed(_decode(archive.read(nav_href)))
    return parser.entries


def _read_ncx_toc(archive: zipfile.ZipFile, ncx_href: str) -> list[_TocEntry]:
    ncx = ET.fromstring(archive.read(ncx_href))
    base = posixpath.dirname(ncx_href)
    entries = []

    def walk(parent, depth):
        for point in parent.iterfind("ncx:navPoint", _NS):
            label = point.find("ncx:navLabel/ncx:text", _NS)
            content = point.find("ncx:content", _NS)
            if content is not None and content.get("src"):
                title = " ".join((label.text or "").split()) if label is not None else ""
                entries.append(_TocEntry(title=title, href=_resolve(base, content.get("src")), depth=depth))
            walk(point, depth + 1)

    nav_map = ncx.find("ncx:navMap", _NS)
    if nav_map is not None:
        walk(nav_map, 0)
    return entries


# MARK: - Content documents


@dataclass
class _Element:
    tag: str
    selector: str
    child_counts: dict[str, int] = field(default_factory=dict)
    """Children seen so far, per tag, for building `:nth-of-type` selectors."""


class _Document(HTMLParser):
    """Plain-text paragraphs of one XHTML document, plus where each element id falls.

    Each paragraph is paired with a CSS selector for the innermost block
    element its text starts in. Selectors use the element's `id` when it has
    one, and otherwise a `tag:nth-of-type(n)` path from the nearest ancestor
    with an id (or from `html`).
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[tuple[str, str]] = []
        """(css selector, text) for each paragraph, in order."""
        self.anchors: dict[str, int] = {}
        """Element id -> index of the first paragraph at or after it."""
        self.first_heading: str | None = None
        self._current: list[str] = []
        self._current_selector: str | None = None
        self._stack: list[_Element] = []
        self._skip_depth = 0
        self._heading_text: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        selector = self._selector_for(tag, attributes.get("id"))
        if tag not in _VOID_TAGS:
            self._stack.append(_Element(tag=tag, selector=selector))

        if tag in _SKIPPED_TAGS:
            self._skip_depth += 1
            return
        if tag in _BLOCK_TAGS:
            self._end_paragraph()
        element_id = attributes.get("id")
        if element_id and element_id not in self.anchors:
            # Paragraph text collected so far belongs before this element.
            self._end_paragraph()
            self.anchors[element_id] = len(self.paragraphs)
        if tag in _HEADING_TAGS and self.first_heading is None and self._heading_text is None:
            self._heading_text = []

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in _HEADING_TAGS and self._heading_text is not None:
            heading = " ".join("".join(self._heading_text).split())
            self.first_heading = heading or None
            self._heading_text = None
        if tag in _BLOCK_TAGS:
            self._end_paragraph()
        if tag in _SKIPPED_TAGS:
            self._skip_depth = max(self._skip_depth - 1, 0)
        # Pop back to the matching open element; tolerates unclosed children.
        for depth in range(len(self._stack) - 1, -1, -1):
            if self._stack[depth].tag == tag:
                del self._stack[depth:]
                break

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._current_selector is None and data.strip():
            self._current_selector = self._innermost_block_selector()
        self._current.append(data)
        if self._heading_text is not None:
            self._heading_text.append(data)

    def close(self):
        super().close()
        self._end_paragraph()

    def title_guess(self, fallback: str) -> str:
        return self.first_heading or fallback

    def _selector_for(self, tag: str, element_id: str | None) -> str:
        parent = self._stack[-1] if self._stack else None
        position = 1
        if parent is not None:
            position = parent.child_counts.get(tag, 0) + 1
            parent.child_counts[tag] = position
        if element_id:
            escaped = element_id.replace("\\", "\\\\").replace('"', '\\"')
            return f'[id="{escaped}"]'
        if parent is None:
            return tag
        return f"{parent.selector} > {tag}:nth-of-type({position})"

    def _innermost_block_selector(self) -> str:
        for element in reversed(self._stack):
            if element.tag in _BLOCK_TAGS or element.tag == "body":
                return element.selector
        return "body"

    def _end_paragraph(self):
        paragraph = " ".join("".join(self._current).split())
        if paragraph:
            self.paragraphs.append((self._current_selector or "body", paragraph))
        self._current = []
        self._current_selector = None


def _read_document(archive: zipfile.ZipFile, href: str) -> _Document:
    document = _Document()
    try:
        document.feed(_decode(archive.read(href)))
    except KeyError:
        pass  # Listed in the manifest but missing from the archive: treat as empty.
    document.close()
    return document


# MARK: - Chapter boundaries


@dataclass
class _Start:
    spine: int
    paragraph: int
    title: str
    href: str
    depth: int


def _chapter_starts(toc: list[_TocEntry], documents: list[_Document], spine_index: dict[str, int]) -> list[_Start]:
    """Map TOC entries to positions in the spine, in reading order.

    Entries pointing outside the spine are dropped. When several entries
    point to the same position, the last (usually most specific, e.g. a
    chapter rather than its enclosing part) wins.
    """
    by_position: dict[tuple[int, int], _Start] = {}
    for entry in toc:
        path, fragment = urldefrag(entry.href)
        spine = spine_index.get(path)
        if spine is None:
            continue
        paragraph = documents[spine].anchors.get(fragment, 0) if fragment else 0
        by_position[(spine, paragraph)] = _Start(
            spine=spine,
            paragraph=paragraph,
            title=entry.title or documents[spine].title_guess(fallback=path),
            href=entry.href,
            depth=entry.depth,
        )
    return [by_position[position] for position in sorted(by_position)]


def _paragraphs_between(
    documents: list[_Document], start: _Start, end: _Start | None
) -> list[tuple[int, str, str]]:
    """(spine index, css selector, text) of each paragraph from `start` up to `end`."""
    last_spine = end.spine if end else len(documents) - 1
    paragraphs = []
    for spine in range(start.spine, last_spine + 1):
        doc_paragraphs = documents[spine].paragraphs
        first = start.paragraph if spine == start.spine else 0
        stop = end.paragraph if end and spine == end.spine else len(doc_paragraphs)
        paragraphs.extend((spine, selector, text) for selector, text in doc_paragraphs[first:stop])
    return paragraphs
