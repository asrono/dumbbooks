#!/usr/bin/env python3
"""Stage 3: Compile any two mirrored one-sentence-per-line folders into a bilingual EPUB."""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

from ebooklib import epub

CSS_STYLES = """\
body {
  font-family: serif;
  line-height: 1.35;
  margin: 0;
  padding: 0;
}

p {
  margin: 0 0 0.45em 0;
}

/* split-vertical (XTeink X4 Pro default profile) */
.page-pair {
  page-break-after: always;
  break-after: page;
  height: 96vh;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  box-sizing: border-box;
}

.top-half {
  height: 47vh;
  overflow: hidden;
  border-bottom: 1px solid #888;
  padding-bottom: 0.4em;
  box-sizing: border-box;
}

.bottom-half {
  height: 47vh;
  overflow: hidden;
  padding-top: 0.4em;
  color: #444;
  box-sizing: border-box;
}

/* simple-split (2-row HTML table fallback) */
table.simple-split {
  width: 100%;
  height: 96%;
  border-collapse: collapse;
  table-layout: fixed;
  page-break-after: always;
  break-after: page;
}

table.simple-split td.split-top {
  height: 48%;
  vertical-align: top;
  border-bottom: 1px solid #888;
  padding: 0 0 0.4em 0;
}

table.simple-split td.split-bottom {
  height: 48%;
  vertical-align: top;
  padding: 0.4em 0 0 0;
  color: #444;
}

/* inline */
.inline-pair {
  margin: 0 0 0.85em 0;
}

.inline-top {
  margin: 0 0 0.2em 0;
}

.inline-bottom {
  margin: 0;
  font-size: 0.9em;
  font-style: italic;
  color: #555;
}

/* pagebreak */
.pb-top {
  margin: 0;
}

.pb-bottom {
  margin: 0;
  color: #444;
  page-break-before: always;
  break-before: page;
}

.pb-after {
  page-break-after: always;
  break-after: page;
}

/* side-by-side */
table.side-by-side {
  width: 100%;
  border-collapse: collapse;
  border: none;
  margin: 0 0 0.8em 0;
}

table.side-by-side td {
  width: 50%;
  vertical-align: top;
  border: none;
  padding: 0 0.5em 0.4em 0;
}

table.side-by-side td.sbs-bottom {
  color: #444;
  padding: 0 0 0.4em 0.5em;
}
"""


def natural_key(path: Path) -> list[int | str]:
    return [
        int(tok) if tok.isdigit() else tok.lower()
        for tok in re.split(r"(\d+)", path.name)
    ]


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def chunk_pairs(
    top_lines: list[str],
    bottom_lines: list[str],
    group_size: int | None,
    max_chars: int | None,
) -> list[tuple[list[str], list[str]]]:
    """Group aligned sentences by fixed count or by max characters in either half."""
    count = min(len(top_lines), len(bottom_lines))
    chunks: list[tuple[list[str], list[str]]] = []
    i = 0

    if max_chars is not None and max_chars > 0:
        while i < count:
            top_group: list[str] = []
            bot_group: list[str] = []
            top_chars = 0
            bot_chars = 0
            while i < count:
                t_line = top_lines[i].strip()
                b_line = bottom_lines[i].strip()
                # Account for the single space inserted when joining sentences
                t_add = len(t_line) + (1 if top_group and t_line else 0)
                b_add = len(b_line) + (1 if bot_group and b_line else 0)
                if top_group and (top_chars + t_add > max_chars or bot_chars + b_add > max_chars):
                    break
                top_group.append(t_line)
                bot_group.append(b_line)
                top_chars += t_add
                bot_chars += b_add
                i += 1
            chunks.append((top_group, bot_group))
    else:
        step = group_size if (group_size and group_size > 0) else 1
        while i < count:
            chunks.append((top_lines[i : i + step], bottom_lines[i : i + step]))
            i += step

    return chunks


def render_chunk(
    top_group: list[str],
    bot_group: list[str],
    layout: str,
    simple_split: bool,
) -> str:
    top_text = html.escape(" ".join(s.strip() for s in top_group if s.strip()))
    bot_text = html.escape(" ".join(s.strip() for s in bot_group if s.strip()))

    if layout == "split-vertical":
        if simple_split:
            return (
                '<table class="simple-split">'
                f'<tr><td class="split-top" height="48%" valign="top"><p>{top_text}</p></td></tr>'
                f'<tr><td class="split-bottom" height="48%" valign="top"><p>{bot_text}</p></td></tr>'
                "</table>"
            )
        return (
            '<div class="page-pair">'
            f'<div class="top-half"><p>{top_text}</p></div>'
            f'<div class="bottom-half"><p>{bot_text}</p></div>'
            "</div>"
        )

    if layout == "inline":
        return (
            '<div class="inline-pair">'
            f'<p class="inline-top">{top_text}</p>'
            f'<p class="inline-bottom">{bot_text}</p>'
            "</div>"
        )

    if layout == "pagebreak":
        return (
            '<div class="pb-after">'
            f'<p class="pb-top">{top_text}</p>'
            f'<p class="pb-bottom">{bot_text}</p>'
            "</div>"
        )

    if layout == "side-by-side":
        return (
            '<table class="side-by-side"><tr>'
            f'<td class="sbs-top"><p>{top_text}</p></td>'
            f'<td class="sbs-bottom"><p>{bot_text}</p></td>'
            "</tr></table>"
        )

    raise ValueError(f"Unsupported layout: {layout}")


def format_chapter_title(stem: str) -> str:
    match = re.fullmatch(r"ch_0*(\d+)", stem, flags=re.IGNORECASE)
    if match:
        return f"Chapter {match.group(1)}"
    return stem.replace("_", " ").title()


def build_epub(
    top_dir: Path,
    bottom_dir: Path,
    out_path: Path,
    layout: str,
    simple_split: bool,
    group_size: int | None,
    max_chars: int | None,
    max_pages: int | None,
    title: str | None,
    author: str,
    lang: str,
) -> None:
    if not top_dir.is_dir():
        raise FileNotFoundError(f"--top folder not found: {top_dir}")
    if not bottom_dir.is_dir():
        raise FileNotFoundError(f"--bottom folder not found: {bottom_dir}")

    top_files = {p.name: p for p in sorted(top_dir.glob("*.txt"), key=natural_key)}
    bottom_files = {
        p.name: p for p in sorted(bottom_dir.glob("*.txt"), key=natural_key)
    }

    only_top = sorted(set(top_files) - set(bottom_files))
    only_bottom = sorted(set(bottom_files) - set(top_files))
    if only_top:
        print(
            f"WARNING: Only in {top_dir.name} (skipped): {', '.join(only_top)}",
            file=sys.stderr,
        )
    if only_bottom:
        print(
            f"WARNING: Only in {bottom_dir.name} (skipped): {', '.join(only_bottom)}",
            file=sys.stderr,
        )

    shared_names = sorted(
        set(top_files) & set(bottom_files), key=lambda n: natural_key(Path(n))
    )
    if not shared_names:
        raise RuntimeError(
            f"No matching .txt files found between {top_dir} and {bottom_dir}."
        )

    # Sensible defaults when neither chunking option is provided
    if group_size is None and max_chars is None:
        if layout == "split-vertical":
            max_chars = 450
        else:
            group_size = 1

    book_title = title or f"{top_dir.name} / {bottom_dir.name}"
    book = epub.EpubBook()
    book.set_identifier(f"bilingual-epub-studio-{top_dir.name}-{bottom_dir.name}")
    book.set_title(book_title)
    book.set_language(lang)
    book.add_author(author)

    style_item = epub.EpubItem(
        uid="style_default",
        file_name="style/main.css",
        media_type="text/css",
        content=CSS_STYLES.encode("utf-8"),
    )
    book.add_item(style_item)

    epub_spine_items: list[epub.EpubHtml] = []
    epub_toc_items: list[epub.EpubHtml] = []
    mismatches = 0
    pages_written = 0

    for name in shared_names:
        if max_pages is not None and pages_written >= max_pages:
            break

        top_lines = read_lines(top_files[name])
        bottom_lines = read_lines(bottom_files[name])

        if len(top_lines) != len(bottom_lines):
            mismatches += 1
            print(
                f"WARNING: Line-count mismatch in {name}: "
                f"{top_dir.name}={len(top_lines)}, {bottom_dir.name}={len(bottom_lines)} "
                f"(pairing first {min(len(top_lines), len(bottom_lines))} lines)",
                file=sys.stderr,
            )

        chunks = chunk_pairs(top_lines, bottom_lines, group_size, max_chars)
        if max_pages is not None:
            remaining = max_pages - pages_written
            chunks = chunks[:remaining]

        if not chunks:
            continue

        if layout == "pagebreak":
            # Emit each paired block (top + bottom together) as its own XHTML spine
            # item so e-readers that ignore CSS page-break-after still break reliably.
            stem = Path(name).stem
            ch_title = format_chapter_title(stem)
            total_in_chapter = len(chunks)
            for idx, (top_g, bot_g) in enumerate(chunks, start=1):
                top_text = html.escape(" ".join(s.strip() for s in top_g if s.strip()))
                bot_text = html.escape(" ".join(s.strip() for s in bot_g if s.strip()))
                counter_html = (
                    f' <span style="color: #777; font-size: 0.85em;">{idx}/{total_in_chapter}</span>'
                )

                ch_pair = epub.EpubHtml(
                    title=f"{ch_title} ({idx})",
                    file_name=f"{stem}_p{idx:03d}.xhtml",
                    lang=lang,
                )
                ch_pair.add_item(style_item)
                ch_pair.set_content(
                    f"<html><head><title>{html.escape(ch_title)}</title>"
                    '<link rel="stylesheet" type="text/css" href="style/main.css"/>'
                    "</head><body>"
                    f'<p class="pb-top">{top_text}</p>'
                    '<hr style="border: 0; border-top: 1px solid #888; margin: 0.8em 0;"/>'
                    f'<p style="margin: 0; color: #444;">{bot_text}{counter_html}</p>'
                    "</body></html>"
                )
                book.add_item(ch_pair)
                epub_spine_items.append(ch_pair)
                # Only add the first page of each real chapter to the TOC so the
                # e-reader chapter list stays clean while every pair still gets
                # its own XHTML spine file for a guaranteed hard page break.
                if idx == 1:
                    ch_pair.title = ch_title
                    epub_toc_items.append(ch_pair)
            pages_written += len(chunks)
            continue

        body_parts = [
            render_chunk(top_g, bot_g, layout=layout, simple_split=simple_split)
            for top_g, bot_g in chunks
        ]
        pages_written += len(chunks)

        stem = Path(name).stem
        ch_title = format_chapter_title(stem)
        ch = epub.EpubHtml(
            title=ch_title,
            file_name=f"{stem}.xhtml",
            lang=lang,
        )
        ch.add_item(style_item)
        ch.set_content(
            f"<html><head><title>{html.escape(ch_title)}</title>"
            '<link rel="stylesheet" type="text/css" href="style/main.css"/>'
            "</head><body>\n"
            + "\n".join(body_parts)
            + "\n</body></html>"
        )
        book.add_item(ch)
        epub_spine_items.append(ch)
        epub_toc_items.append(ch)

    if not epub_spine_items:
        raise RuntimeError("No content generated (check input files and --max-pages).")

    book.toc = tuple(epub_toc_items)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", *epub_spine_items]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    epub.write_epub(str(out_path), book)

    mode_desc = f"{layout} (simple-split)" if (layout == "split-vertical" and simple_split) else layout
    chunk_desc = f"max-chars={max_chars}" if max_chars else f"group-size={group_size}"
    print(
        f"Built {out_path} | {len(epub_toc_items)} chapters, {pages_written} blocks/pages "
        f"| layout={mode_desc}, {chunk_desc}"
        + (f" | {mismatches} line-count warning(s)" if mismatches else "")
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pair two mirrored one-sentence-per-line folders into a bilingual EPUB."
    )
    parser.add_argument("--top", type=Path, required=True, help="Top/primary folder")
    parser.add_argument(
        "--bottom", type=Path, required=True, help="Bottom/secondary folder"
    )
    parser.add_argument("--out", type=Path, required=True, help="Output .epub path")
    parser.add_argument(
        "--layout",
        choices=("inline", "pagebreak", "side-by-side", "split-vertical"),
        default="split-vertical",
        help="Layout mode (default: split-vertical)",
    )
    parser.add_argument(
        "--simple-split",
        action="store_true",
        help="Use a 2-row HTML table fallback for split-vertical (for e-readers ignoring Flexbox/vh).",
    )
    chunk_group = parser.add_mutually_exclusive_group()
    chunk_group.add_argument(
        "--group-size",
        type=int,
        default=None,
        help="Number of sentences per group/half-page.",
    )
    chunk_group.add_argument(
        "--max-chars",
        type=int,
        default=None,
        help="Max characters per half-page, checked against whichever side is longer (default: 450 for split-vertical).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Limit output to the first N blocks/pages (e.g., 3 for quick e-reader tests).",
    )
    parser.add_argument("--title", type=str, default=None, help="EPUB title metadata")
    parser.add_argument(
        "--author",
        type=str,
        default="Bilingual EPUB Studio",
        help="EPUB author metadata",
    )
    parser.add_argument("--lang", type=str, default="en", help="EPUB language code")
    args = parser.parse_args()

    build_epub(
        top_dir=args.top,
        bottom_dir=args.bottom,
        out_path=args.out,
        layout=args.layout,
        simple_split=args.simple_split,
        group_size=args.group_size,
        max_chars=args.max_chars,
        max_pages=args.max_pages,
        title=args.title,
        author=args.author,
        lang=args.lang,
    )


if __name__ == "__main__":
    main()
