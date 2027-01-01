# Bilingual EPUB Studio

A token-efficient Antigravity pipeline for translating books, adapting them to CEFR levels (A1/A2/B1/B2), compiling bilingual EPUBs tuned for the **XTeink X4 Pro**, and generating page-aligned target-language MP3 audiobooks for your phone.

## Setup

```bash
pip install -r requirements.txt
```

For Stage 4 MP3 conversion, install [`ffmpeg`](https://ffmpeg.org/) locally (e.g., `winget install Gyan.FFmpeg` on Windows, `brew install ffmpeg` on macOS, or `apt install ffmpeg` on Linux).

Drop any `.epub` into `books/<book_name>/source.epub` (the `books/` folder, all `*.epub`, and all generated audio files are ignored by Git).

## Quick Reference

### 1. Unpack an EPUB (`Stage 1`)
```bash
python scripts/unpack_epub.py books/my_book/source.epub --out books/my_book/text/chapters
```

### 2. Simplify & Translate (`Stage 2` — via Antigravity chat)
Uses two specialized `flash` subagents (configured in `.agents/agents/`):
- **`chapter-simplifier` (Stage 2a):** freely rewrites `text/chapters/` into truly natural CEFR levels (e.g., `text/en_a1/`), splitting long sentences into short ones (one sentence per line).
- **`chapter-translator` (Stage 2b):** translates the simplified base text (e.g., `text/en_a1/` → `text/fr_a1/`, `es_a1/`, `de_a1/`) with **strict 1:1 line alignment**.

Existing files are always skipped so large books are resume-safe.

### 3. Compile a Bilingual EPUB (`Stage 3`)
```bash
# XTeink X4 Pro profile: clean chapter TOC, hard spine-level page break per pair, inline 1/28 counter
python scripts/build_epub.py \
  --top books/my_book/text/fr_a1 \
  --bottom books/my_book/text/en_a1 \
  --out books/my_book/epubs/my_book_fr_a1_en_a1.epub \
  --layout pagebreak \
  --max-chars 450 \
  --lang fr
```

### 4. Generate Page-Aligned MP3 Audiobooks (`Stage 4`)
Uses **Gemini 3.8 Flash-Lite TTS** (`Charon`, `speechMetadata.style`) and converts locally via `ffmpeg` to compact 64 kbps mono MP3s matching your EPUB page numbers (`ch_05_p001-005.mp3`, etc.), keeping lossless WAVs in a separate `wav/` folder.

```powershell
$env:GEMINI_API_KEY = "<your-key>"

# Preview exact page bundles & char counts (free)
python scripts/build_audiobook.py --mode dry-run --text-dir books/my_book/text/fr_a1 --align-dir books/my_book/text/en_a1 --out-dir books/my_book/audio/fr_a1/mp3 --max-chars 450 --pages-per-audio 10

# Immediate generation
python scripts/build_audiobook.py --mode direct --text-dir books/my_book/text/fr_a1 --align-dir books/my_book/text/en_a1 --out-dir books/my_book/audio/fr_a1/mp3 --max-chars 450 --pages-per-audio 10

# Half-price overnight Batch API (-50%)
python scripts/build_audiobook.py --mode batch-submit --text-dir books/my_book/text/fr_a1 --align-dir books/my_book/text/en_a1 --out-dir books/my_book/audio/fr_a1/mp3 --max-chars 450 --pages-per-audio 10
python scripts/build_audiobook.py --mode batch-collect --out-dir books/my_book/audio/fr_a1/mp3
```

## License

MIT License — see [LICENSE](LICENSE).
