# Dumbbooks

Turn any EPUB into an **easy-to-read bilingual e-book** (CEFR A1/A2/B1/B2) formatted cleanly for small portrait e-readers like the **XTeink X4 Pro** — plus optional **page-aligned MP3 audiobooks** for your phone.

Designed to work straight from chat in **Antigravity**, **Claude Code**, **OpenAI Codex**, or any agentic coding tool that reads `AGENTS.md`.

---

## Before & After (What It Actually Does)

### Input — Original Dutch Novel
> Terwijl de gure oktoberwind tegen de ruiten van het oude station beukte, tuurde Lotte vol twijfel door de beslagen ramen naar het verlaten perron, zich afvragend of de laatste trein ooit nog zou verschijnen.

### Output — On Your E-Reader Screen
Short, natural **A1 Dutch** on top, a thin divider in the middle, matching **A1 English** underneath, and a subtle page counter right at the end:

```text
┌────────────────────────────────────┐
│  De koude wind waait hard tegen    │
│  het oude station.                 │
│                                    │
│  Lotte kijkt door het raam naar    │
│  buiten. Er is niemand op het      │
│  perron.                           │
│                                    │
│  Zij wacht op de laatste trein.    │
│  Komt de trein nog?                │
│ ────────────────────────────────── │
│  The cold wind blows hard against  │
│  the old station.                  │
│                                    │
│  Lotte looks out through the       │
│  window. Nobody is on the          │
│  platform.                         │
│                                    │
│  She waits for the last train.     │
│  Is the train still coming?  1/24  │
└────────────────────────────────────┘
```

Long, tangled sentences are **freely split into short, natural sentences** first (so it genuinely feels like A1/A2 instead of a stiff word-for-word translation). Only then is each short sentence translated **line-for-line** into the support language underneath.

---

## Quick Start (3 Steps)

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
   *(Optional, only for MP3 audiobooks: install [`ffmpeg`](https://ffmpeg.org/) and copy `.env.example` → `.env` with your `GEMINI_API_KEY`.)*

2. **Drop in a book:**
   Place any `.epub` at:
   ```text
   books/my_book/source.epub
   ```
   *(Your books, generated EPUBs, audio, and `.env` are all ignored by Git.)*

3. **Open the folder in Antigravity, Claude Code, or Codex** and ask in plain English using the prompts below.

---

## Example Prompts (Antigravity · Claude Code · OpenAI Codex)

Because [`AGENTS.md`](AGENTS.md) lives in the repo root, your AI tool automatically knows how to unpack the book, delegate chapter work cleanly (resume-safe, skipping finished chapters), and compile the final EPUB.

### 1. Test the first chapter
> Unpack `books/my_book/source.epub`. Freely simplify Chapter 1 to A1 Dutch (`nl_a1`), then translate it line-by-line to A1 English (`en_a1`). Build a 10-page sample EPUB so I can test the fit on my e-reader.

### 2. Finish the entire book
> Continue simplifying the rest of `books/my_book` into `nl_a1` and translating 1:1 into `en_a1`. Skip chapters that already exist. When finished, compile the complete bilingual EPUB with `nl_a1` on top and `en_a1` on the bottom.

### 3. Build a different reading level from the same book
> Take the same `books/my_book` and create a B1 version (`nl_b1`) paired with the original text underneath.

### 4. Read in your target language directly (e.g. English book → Spanish A1)
> Simplify Chapter 1 of `books/my_english_book` freely to A1 English, then translate it 1:1 to Castellano A1 Spanish. Compile a bilingual EPUB with Spanish on top and English below.

### 5. Create page-aligned audio for your phone *(optional)*
> Generate target-language MP3 audiobooks for `books/my_book` grouped into 10-page files so each MP3 matches my e-reader page numbers. Use batch mode to cut the cost in half.

---

## Optional Audio for Your Phone

Dumbbooks can optionally generate **slow, calm, narrator-style MP3s** in your target language only (using **Gemini 3.8 Flash-Lite TTS**, where style directions stay separate and are never read aloud).

- Audio files are grouped into **exact page ranges matching your EPUB** (e.g. `ch_01_p001-010.mp3`, `ch_01_p011-020.mp3`).
- Compact **64 kbps mono MP3s** (~0.5 MB/min) keep an entire audiobook small enough for any phone.
- Supports **Batch API mode (50% cheaper)** for overnight full-book generation.
- Open the folder in **Smart Audiobook Player** / **Voice** (Android) or **BookPlayer** (iOS) to remember your exact position across files.

---

## Technical Reference

Interested in the underlying scripts, flags, and project structure? Everything is documented in [`AGENTS.md`](AGENTS.md).

## License

MIT License — see [LICENSE](LICENSE).
