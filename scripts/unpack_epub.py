#!/usr/bin/env python3
"""Stage 1: Unpack an EPUB into plain-text one-sentence-per-line chapter files."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import ebooklib
from bs4 import BeautifulSoup
from ebooklib import epub

ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "st", "jr", "sr", "vs", "etc",
    "e.g", "i.e", "cf", "no", "vol", "fig", "inc", "ltd", "co",
    "m", "mme", "mlle", "mm", "av", "bd",
}

BLOCK_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote")
SENTENCE_BOUNDARY_RE = re.compile(
    r"""(?<=[.!?…])(?:["'”’»)\]]*)\s+(?=[A-ZÀ-ÖØ-Þ0-9"'“‘«(\[])"""
)
WS_RE = re.compile(r"\s+")


def normalize_whitespace(text: str) -> str:
    return WS_RE.sub(" ", text.replace("\xa0", " ")).strip()


def split_sentences(text: str) -> list[str]:
    """Split a single paragraph/block into one sentence per line."""
    text = normalize_whitespace(text)
    if not text:
        return []

    raw_parts = SENTENCE_BOUNDARY_RE.split(text)
    sentences: list[str] = []

    for part in raw_parts:
        part = part.strip()
        if not part:
            continue
        if sentences:
            prev = sentences[-1]
            # Avoid splitting after common abbreviations or single-letter initials
            tail_match = re.search(r"([A-Za-zÀ-ÖØ-öø-ÿ.]+)\.$", prev)
            if tail_match:
                token = tail_match.group(1).lower().rstrip(".")
                if token in ABBREVIATIONS or len(token) == 1:
                    sentences[-1] = f"{prev} {part}"
                    continue
        sentences.append(part)

    return sentences


def extract_blocks(html_bytes: bytes) -> list[str]:
    """Extract readable block text from an XHTML/HTML chapter document."""
    soup = BeautifulSoup(html_bytes, "html.parser")
    for tag in soup(["script", "style", "head", "nav"]):
        tag.decompose()

    blocks: list[str] = []
    elements = soup.find_all(BLOCK_TAGS)

    if elements:
        for el in elements:
            # Skip nested block tags whose parents will already emit them
            if el.find_parent(BLOCK_TAGS) is not None:
                continue
            text = normalize_whitespace(el.get_text(" ", strip=True))
            if text:
                blocks.append(text)
    else:
        body = soup.body or soup
        for line in body.get_text("\n", strip=True).splitlines():
            text = normalize_whitespace(line)
            if text:
                blocks.append(text)

    return blocks


def iter_spine_documents(book: epub.EpubBook) -> list[epub.EpubItem]:
    """Return document items in reading (spine) order."""
    items_by_id = {
        item.get_id(): item
        for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT)
    }
    ordered: list[epub.EpubItem] = []
    seen: set[str] = set()

    for idref, _linear in book.spine:
        item = items_by_id.get(idref)
        if item is not None and idref not in seen:
            ordered.append(item)
            seen.add(idref)

    # Fallback if spine is incomplete
    if not ordered:
        ordered = list(items_by_id.values())

    return ordered


def unpack_epub(epub_path: Path, out_dir: Path, min_words: int = 20) -> int:
    if not epub_path.exists():
        raise FileNotFoundError(f"EPUB not found: {epub_path}")

    book = epub.read_epub(str(epub_path), options={"ignore_ncx": True})
    docs = iter_spine_documents(book)

    extracted: list[list[str]] = []
    for item in docs:
        blocks = extract_blocks(item.get_content())
        sentences: list[str] = []
        for block in blocks:
            sentences.extend(split_sentences(block))
        word_count = sum(len(s.split()) for s in sentences)
        if sentences and word_count >= min_words:
            extracted.append(sentences)

    if not extracted:
        raise RuntimeError(
            "No chapters extracted. Try lowering --min-words (e.g., --min-words 0)."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    pad = max(2, len(str(len(extracted))))

    for idx, sentences in enumerate(extracted, start=1):
        out_file = out_dir / f"ch_{idx:0{pad}d}.txt"
        out_file.write_text("\n".join(sentences) + "\n", encoding="utf-8")

    total_lines = sum(len(ch) for ch in extracted)
    print(
        f"Unpacked {len(extracted)} chapters ({total_lines} lines) -> {out_dir}"
    )
    return len(extracted)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract EPUB chapters into one-sentence-per-line plain-text files."
    )
    parser.add_argument("epub", type=Path, help="Path to the input .epub file")
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output folder for ch_01.txt, ch_02.txt, etc.",
    )
    parser.add_argument(
        "--min-words",
        type=int,
        default=20,
        help="Skip spine items with fewer than this many words (default: 20; use 0 to keep all).",
    )
    args = parser.parse_args()
    unpack_epub(args.epub, args.out, min_words=args.min_words)


if __name__ == "__main__":
    main()
