# Bilingual EPUB Studio — Project Manual (`AGENTS.md`)

This workspace implements a token-efficient 4-stage pipeline for translating, simplifying (CEFR A1/A2/B1/B2), compiling bilingual EPUBs tuned for the **XTeink X4 Pro**, and generating page-aligned target-language MP3 audiobooks with **Gemini 3.8 Flash-Lite TTS**.

## 1. Folder Structure

Keep every book under `books/<book_name>/` (ignored by Git):

```text
books/<book_name>/
├── source.epub                  # Original EPUB (never modified)
├── text/
│   ├── chapters/                # Stage 1 plain text: ch_01.txt, ch_02.txt... (1 sentence/line)
│   ├── en_a1/                   # Optional simplified A1 English (mirrored line count)
│   ├── en_a2/                   # Optional simplified A2 English
│   ├── en_b1/                   # Optional simplified B1 English
│   ├── es_a1/                   # Optional A1 Spanish (Castellano)
│   └── de_a1/                   # Optional A1 German
├── epubs/                       # Stage 3 compiled bilingual EPUBs
│   └── samples/                 # Calibration builds (e.g., 3p / 10p)
└── audio/                       # Stage 4 page-aligned MP3 bundles (e.g., es_a1/)
    └── samples/                 # Short voice test clips
```

Every language or CEFR folder under `text/` mirrors `text/chapters/` with **strict one-sentence-per-line alignment**: line `N` in one folder must always correspond to line `N` in every other folder.

## 2. Stage 1: Unpack EPUB (`scripts/unpack_epub.py`)

Extract chapter text from any `.epub` into `ch_01.txt`, `ch_02.txt`, etc. (HTML/XML stripped, one sentence per line):

```bash
python scripts/unpack_epub.py "books/<book_name>/source.epub" --out "books/<book_name>/text/chapters"
```

Never ask an LLM to read or rewrite raw EPUB HTML/XML directly.

## 3. Stage 2: Simplification & Translation (2-Subagent Delegation Rule)

Stage 2 splits **free CEFR simplification** from **strict 1:1 translation** so long literary sentences can actually be broken down into short, natural A1/A2 sentences:

- **Stage 2a — Free CEFR Simplification (`chapter-simplifier`):**
  - Delegate to **`.agents/agents/chapter-simplifier.md`** (`model: flash`).
  - Reads `text/chapters/ch_XX.txt` and writes e.g. `text/en_a1/ch_XX.txt` (or `en_a2/`, `en_b1/`).
  - **No 1:1 line-count constraint** against `text/chapters/`: it freely splits long/complex sentences into multiple short, simple sentences (still outputting **one sentence per line**).
  - The resulting simplified folder becomes the clean base text for Stage 2b.
- **Stage 2b — Strict 1:1 Translation (`chapter-translator`):**
  - Delegate to **`.agents/agents/chapter-translator.md`** (`model: flash`).
  - Reads the simplified base folder (e.g. `text/en_a1/ch_XX.txt`) and writes target language (e.g. `text/fr_a1/ch_XX.txt`, `text/es_a1/ch_XX.txt`, `text/de_a1/ch_XX.txt`).
  - **Strict 1:1 line alignment** against its input folder so line `N` in `fr_a1/` always matches line `N` in `en_a1/`.
- *(Legacy option: if you explicitly want to pair simplified English directly with the original `chapters/`, ask for 1:1 simplification using `chapter-translator` instead.)*
- **Rules for both subagents:**
  - Invoke per file (or in small parallel batches) on `flash` / low reasoning. Avoid High/Extra reasoning and avoid Orchestrator for bulk work.
  - **Resume-safe**: Always skip any chapter file that already exists in the target folder unless the user explicitly asks to overwrite it.
  - **Quiet chat**: Never print full translated or source chapters in the main conversation. Only report short status lines (e.g., `Done: ch_05.txt`).
  - After Stage 2b, verify line counts in the target folder match the Stage 2a base folder before compiling.

## 4. Stage 3: Compile EPUB (`scripts/build_epub.py`)

Pair any two mirrored folders under `text/` at zero LLM token cost:

```bash
python scripts/build_epub.py \
  --top "books/<book_name>/text/es_a1" \
  --bottom "books/<book_name>/text/en_a1" \
  --out "books/<book_name>/epubs/<book_name>_es_a1_en_a1.epub" \
  --layout pagebreak \
  --max-chars 450 \
  --lang es
```

### Supported Flags
- `--top FOLDER` / `--bottom FOLDER`: Any two mirrored folders (e.g., `es_a1` + `en_a1`, or `en_a2` + `chapters`).
- `--out PATH`: Output `.epub` path.
- `--layout`:
  - `pagebreak` (**recommended for XTeink X4 Pro**): emits each top + bottom pair together in its own separate XHTML spine file with a thin horizontal divider, forcing a reliable hard page break after every pair even when e-readers ignore CSS `page-break-*`.
  - `split-vertical`: `96vh` flex container with two `47vh` halves (`--simple-split` uses a 2-row HTML table fallback).
  - `inline`: bottom text directly below top text in muted italic.
  - `side-by-side`: borderless 2-column HTML table.
- `--max-chars C`: Group sentences up to `C` characters per half-page (including spaces), checked against **whichever side is longer**.
- `--group-size N`: Fixed number of sentences per block/page.
- `--max-pages P`: Limit output to the first `P` paired pages for quick calibration tests.
- `--title TITLE` / `--author AUTHOR` / `--lang CODE`: Optional EPUB metadata overrides.

## 5. Stage 4: Page-Aligned MP3 Audiobook (`scripts/build_audiobook.py`)

Reuses `chunk_pairs()` from `scripts/build_epub.py` so every MP3 matches the exact page numbers on the XTeink X4 Pro (default: **10 pages per MP3**, e.g. `ch_08_p001-010.mp3`). Converts Gemini's WAV output to compact **64 kbps mono MP3** locally via `ffmpeg`.

- **Default model:** `gemini-3.8-flash-lite-tts` (uses `speechMetadata.style` so style instructions are never read aloud)
- **Default voice:** `Charon`
- **Default style (Castellano):** `"Castellano Spanish (Spain), very slow, calm, well articulated, warm audiobook narrator"`
- **API key:** Read strictly from `GEMINI_API_KEY` environment variable (never hardcoded or saved to files).

```bash
# Preview exact page ranges and character counts (zero API cost)
python scripts/build_audiobook.py --mode dry-run --text-dir "books/<book_name>/text/es_a1" --align-dir "books/<book_name>/text/en_a1" --out-dir "books/<book_name>/audio/es_a1" --max-chars 450 --pages-per-audio 10

# Immediate generation
python scripts/build_audiobook.py --mode direct --text-dir "books/<book_name>/text/es_a1" --align-dir "books/<book_name>/text/en_a1" --out-dir "books/<book_name>/audio/es_a1" --max-chars 450 --pages-per-audio 10

# Overnight Batch API (-50% cost)
python scripts/build_audiobook.py --mode batch-submit --text-dir "books/<book_name>/text/es_a1" --align-dir "books/<book_name>/text/en_a1" --out-dir "books/<book_name>/audio/es_a1" --max-chars 450 --pages-per-audio 10
python scripts/build_audiobook.py --mode batch-collect --out-dir "books/<book_name>/audio/es_a1"
```

## 6. XTeink X4 Pro Default Profile

- **Layout:** `--layout pagebreak` (one XHTML spine file per paired block, thin center divider, muted `#444` bottom text).
- **Chunking:** `--max-chars 450` (checked against both sides).
- **Calibration:** Build a 10-page sample (`--max-pages 10`) before compiling a full book to verify fit.
