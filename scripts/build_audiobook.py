#!/usr/bin/env python3
"""Stage 4 (Audiobook): Build page-aligned 10-page MP3 bundles via Gemini TTS.

Reuses chunk_pairs() from scripts/build_epub.py so every audio file matches the
exact page range shown on the XTeink X4 Pro EPUB (e.g., ch_08_p001-010.mp3).

Supports:
  --mode dry-run        Preview page bundles & char counts (zero API cost)
  --mode direct         Generate MP3s immediately via generateContent
  --mode batch-submit   Submit all pending bundles as a Gemini Batch API job (-50%)
  --mode batch-collect  Download completed Batch API job outputs and save MP3s
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path

# Reuse exact EPUB chunking logic so audio pages match e-reader pages 1:1
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_epub import chunk_pairs, natural_key, read_lines  # noqa: E402

DEFAULT_MODEL = "gemini-3.8-flash-lite-tts"
DEFAULT_VOICE = "Charon"
DEFAULT_STYLE = (
    "Castellano Spanish (Spain), very slow, calm, well articulated, warm audiobook narrator"
)


def find_ffmpeg() -> str | None:
    path = shutil.which("ffmpeg")
    if path:
        return path
    # Check common WinGet user-install location before shell restart
    winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget_root.exists():
        matches = list(winget_root.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"))
        if matches:
            return str(matches[0])
    return None


def pcm_or_audio_to_mp3(
    audio_bytes: bytes,
    mime_type: str,
    out_mp3: Path,
    wav_dir: Path | None = None,
    bitrate: str = "64k",
) -> None:
    """Save lossless WAV into a separate folder and convert to compact mono MP3 via ffmpeg."""
    ffmpeg = find_ffmpeg()
    out_mp3.parent.mkdir(parents=True, exist_ok=True)

    keep_wav = wav_dir is not None
    if keep_wav:
        wav_dir.mkdir(parents=True, exist_ok=True)
        wav_path = wav_dir / out_mp3.with_suffix(".wav").name
    else:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            wav_path = Path(tmp.name)

    try:
        if "pcm" in mime_type.lower() or "l16" in mime_type.lower():
            sample_rate = 24000
            if "rate=" in mime_type:
                try:
                    sample_rate = int(mime_type.split("rate=")[1].split(";")[0])
                except ValueError:
                    pass
            with wave.open(str(wav_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_bytes)
        else:
            wav_path.write_bytes(audio_bytes)

        if not ffmpeg:
            fallback = out_mp3.with_suffix(".wav")
            if not keep_wav:
                shutil.move(str(wav_path), str(fallback))
            print(
                f"WARNING: ffmpeg not found; saved WAV instead -> {wav_path if keep_wav else fallback}",
                file=sys.stderr,
            )
            return

        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(wav_path),
                "-ac",
                "1",
                "-b:a",
                bitrate,
                str(out_mp3),
            ],
            check=True,
        )
    finally:
        if not keep_wav and wav_path.exists():
            wav_path.unlink(missing_ok=True)


def build_tts_request_body(text: str, model: str, voice: str, style: str) -> dict:
    """Construct Gemini TTS generateContent payload (uses speechMetadata on 3.8)."""
    if "3.8" in model:
        part: dict = {"text": text}
        if style.strip():
            part["speechMetadata"] = {"style": style.strip()}
        contents = [{"role": "user", "parts": [part]}]
    else:
        prompt = f"{style.strip()}\n\n{text}" if style.strip() else text
        contents = [{"parts": [{"text": prompt}]}]

    return {
        "contents": contents,
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice}
                }
            },
        },
    }


def collect_bundles(
    text_dir: Path,
    align_dir: Path | None,
    out_dir: Path,
    max_chars: int,
    pages_per_audio: int,
    chapters_filter: set[str] | None,
    overwrite: bool,
    pause_tag: str = "",
) -> list[dict]:
    """Compute page-aligned audio bundles matching build_epub.py exactly."""
    if not text_dir.is_dir():
        raise FileNotFoundError(f"--text-dir not found: {text_dir}")

    text_files = sorted(text_dir.glob("*.txt"), key=natural_key)
    if chapters_filter:
        text_files = [
            p for p in text_files if p.name in chapters_filter or p.stem in chapters_filter
        ]

    bundles: list[dict] = []
    for text_path in text_files:
        top_lines = read_lines(text_path)
        if align_dir is not None:
            align_path = align_dir / text_path.name
            if align_path.exists():
                bot_lines = read_lines(align_path)
                if len(top_lines) != len(bot_lines):
                    print(
                        f"WARNING: Line-count mismatch in {text_path.name}: "
                        f"{text_dir.name}={len(top_lines)}, {align_dir.name}={len(bot_lines)}",
                        file=sys.stderr,
                    )
            else:
                bot_lines = top_lines
        else:
            bot_lines = top_lines

        page_chunks = chunk_pairs(top_lines, bot_lines, group_size=None, max_chars=max_chars)
        total_pages = len(page_chunks)
        pad = max(3, len(str(total_pages)))

        for start_idx in range(0, total_pages, pages_per_audio):
            group = page_chunks[start_idx : start_idx + pages_per_audio]
            p_start = start_idx + 1
            p_end = start_idx + len(group)
            stem = text_path.stem
            key = f"{stem}_p{p_start:0{pad}d}-{p_end:0{pad}d}"
            out_mp3 = out_dir / f"{key}.mp3"

            # Join target-language sentences only (never include alignment side in audio)
            sentences = [
                s.strip()
                for top_g, _bot_g in group
                for s in top_g
                if s.strip()
            ]
            if pause_tag.strip():
                text = f" {pause_tag.strip()} ".join(sentences).strip()
            else:
                text = "\n".join(sentences).strip()

            if not text:
                continue
            if out_mp3.exists() and not overwrite:
                continue

            bundles.append(
                {
                    "key": key,
                    "chapter": text_path.name,
                    "p_start": p_start,
                    "p_end": p_end,
                    "text": text,
                    "out_mp3": out_mp3,
                }
            )

    return bundles


def load_dotenv_if_present() -> None:
    """Load KEY=VALUE pairs from a local .env file without extra dependencies."""
    for candidate in (Path.cwd() / ".env", SCRIPT_DIR.parent / ".env"):
        if not candidate.is_file():
            continue
        for raw_line in candidate.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
        break


def get_api_key() -> str:
    load_dotenv_if_present()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. "
            "Add it to your local .env file or set the GEMINI_API_KEY environment variable."
        )
    return key


def run_direct(
    bundles: list[dict],
    model: str,
    voice: str,
    style: str,
    bitrate: str,
    wav_dir: Path | None,
) -> None:
    api_key = get_api_key()
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )

    for idx, bundle in enumerate(bundles, start=1):
        body = build_tts_request_body(bundle["text"], model=model, voice=voice, style=style)
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=240) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Gemini API error {exc.code} on {bundle['key']}: {err_body}") from exc

        part = data["candidates"][0]["content"]["parts"][0]
        inline = part["inlineData"]
        audio_bytes = base64.b64decode(inline["data"])
        mime = inline.get("mimeType", "audio/L16;rate=24000")
        pcm_or_audio_to_mp3(audio_bytes, mime, bundle["out_mp3"], wav_dir=wav_dir, bitrate=bitrate)
        print(
            f"[{idx}/{len(bundles)}] Done: {bundle['out_mp3'].name} "
            f"({len(bundle['text'])} chars)"
        )


def run_batch_submit(
    bundles: list[dict],
    out_dir: Path,
    model: str,
    voice: str,
    style: str,
    manifest_path: Path,
) -> None:
    api_key = get_api_key()
    out_dir.mkdir(parents=True, exist_ok=True)
    inlined_requests = [
        {
            "request": build_tts_request_body(
                b["text"], model=model, voice=voice, style=style
            ),
            "metadata": {"key": b["key"]},
        }
        for b in bundles
    ]

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:batchGenerateContent?key={api_key}"
    )
    payload = {
        "batch": {
            "display_name": f"audiobook_{out_dir.name}_{len(bundles)}_chunks",
            "input_config": {"requests": {"requests": inlined_requests}},
        }
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as resp:
            job = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Batch submit error {exc.code}: {err_body}") from exc

    job_name = job.get("name", "")
    manifest = {
        "job_name": job_name,
        "model": model,
        "voice": voice,
        "style": style,
        "state": job.get("metadata", {}).get("state", "UNKNOWN"),
        "targets": {b["key"]: str(b["out_mp3"]) for b in bundles},
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Submitted batch job: {job_name} ({len(bundles)} chunks)")
    print(f"Saved manifest -> {manifest_path}")


def run_batch_collect(manifest_path: Path, bitrate: str, wav_dir: Path | None) -> None:
    if not manifest_path.exists():
        raise FileNotFoundError(f"Batch manifest not found: {manifest_path}")
    api_key = get_api_key()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    job_name = manifest["job_name"]

    url = f"https://generativelanguage.googleapis.com/v1beta/{job_name}?key={api_key}"
    try:
        with urllib.request.urlopen(url, timeout=120) as resp:
            job = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Batch poll error {exc.code}: {err_body}") from exc

    meta = job.get("metadata", {})
    state = meta.get("state") or job.get("state", "UNKNOWN")
    print(f"Job {job_name} state: {state}")

    if not job.get("done"):
        print("Job is not finished yet. Check back later and re-run --mode batch-collect.")
        return

    if "error" in job:
        raise RuntimeError(f"Batch job failed: {json.dumps(job['error'])}")

    response = job.get("response", {})
    inlined = (
        response.get("inlinedResponses", {}).get("inlinedResponses")
        or response.get("inlined_responses", {}).get("inlined_responses")
        or []
    )
    if not inlined:
        raise RuntimeError(
            "Batch job completed, but no inline responses were found. "
            f"Raw keys: {list(response.keys())}"
        )

    targets = manifest["targets"]
    saved = 0
    for item in inlined:
        key = item.get("metadata", {}).get("key")
        out_str = targets.get(key)
        if not out_str:
            continue
        if "error" in item:
            print(f"WARNING: Chunk {key} failed: {item['error']}", file=sys.stderr)
            continue
        resp_body = item.get("response", {})
        part = resp_body["candidates"][0]["content"]["parts"][0]
        inline = part["inlineData"]
        audio_bytes = base64.b64decode(inline["data"])
        mime = inline.get("mimeType", "audio/L16;rate=24000")
        out_mp3 = Path(out_str)
        pcm_or_audio_to_mp3(audio_bytes, mime, out_mp3, wav_dir=wav_dir, bitrate=bitrate)
        saved += 1
        print(f"Saved: {out_mp3.name}")

    print(f"Collected {saved}/{len(targets)} MP3 bundle(s).")


def parse_chapter_list(raw: str | None) -> set[str] | None:
    if not raw:
        return None
    return {tok.strip() for tok in re.split(r"[,;\s]+", raw) if tok.strip()}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build 10-page aligned MP3 audiobook bundles via Gemini TTS."
    )
    parser.add_argument(
        "--mode",
        choices=("dry-run", "direct", "batch-submit", "batch-collect"),
        default="dry-run",
    )
    parser.add_argument("--text-dir", type=Path, help="Target-language folder (e.g., books/mistborn/es_a1)")
    parser.add_argument(
        "--align-dir",
        type=Path,
        default=None,
        help="Optional companion folder used in build_epub.py so page breaks match identically.",
    )
    parser.add_argument("--out-dir", type=Path, help="Output folder for MP3 bundles")
    parser.add_argument("--max-chars", type=int, default=450, help="Match build_epub.py --max-chars (default: 450)")
    parser.add_argument("--pages-per-audio", type=int, default=10, help="EPUB pages combined per MP3 (default: 10)")
    parser.add_argument("--chapters", type=str, default=None, help="Optional filter (e.g., ch_08 or ch_08,ch_09)")
    parser.add_argument("--max-bundles", type=int, default=None, help="Limit number of bundles processed (e.g., 1 for a quick test)")
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL)
    parser.add_argument("--voice", type=str, default=DEFAULT_VOICE)
    parser.add_argument("--style", type=str, default=DEFAULT_STYLE)
    parser.add_argument(
        "--pause-tag",
        type=str,
        default="",
        help="Optional inline Gemini 3.8 cue inserted between sentences (e.g., '<short pause>').",
    )
    parser.add_argument(
        "--wav-dir",
        type=Path,
        default=None,
        help="Separate folder to keep original lossless WAV files (default: <out-dir>_wav).",
    )
    parser.add_argument("--bitrate", type=str, default="64k", help="Mono MP3 bitrate (default: 64k)")
    parser.add_argument("--manifest", type=Path, default=None, help="Path for Batch API job manifest JSON")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing MP3 bundles")
    args = parser.parse_args()

    if args.mode == "batch-collect":
        if not args.manifest:
            if not args.out_dir:
                raise SystemExit("--manifest or --out-dir is required for batch-collect")
            args.manifest = args.out_dir / "batch_manifest.json"
        wav_dir = args.wav_dir or (args.out_dir.parent / f"{args.out_dir.name}_wav" if args.out_dir else None)
        run_batch_collect(args.manifest, bitrate=args.bitrate, wav_dir=wav_dir)
        return

    if not args.text_dir or not args.out_dir:
        raise SystemExit("--text-dir and --out-dir are required for this mode.")

    wav_dir = args.wav_dir or (
        args.out_dir.parent / "wav"
        if args.out_dir.name == "mp3"
        else args.out_dir.parent / f"{args.out_dir.name}_wav"
    )

    bundles = collect_bundles(
        text_dir=args.text_dir,
        align_dir=args.align_dir,
        out_dir=args.out_dir,
        max_chars=args.max_chars,
        pages_per_audio=args.pages_per_audio,
        chapters_filter=parse_chapter_list(args.chapters),
        overwrite=args.overwrite,
        pause_tag=args.pause_tag,
    )
    if args.max_bundles is not None and args.max_bundles > 0:
        bundles = bundles[: args.max_bundles]

    if args.mode == "dry-run":
        ffmpeg = find_ffmpeg()
        total_chars = sum(len(b["text"]) for b in bundles)
        print(
            f"Dry run: {len(bundles)} pending bundle(s), {total_chars} total chars "
            f"| max-chars={args.max_chars}, pages-per-audio={args.pages_per_audio} "
            f"| ffmpeg={'OK' if ffmpeg else 'MISSING'}"
        )
        for b in bundles:
            print(f"  - {b['out_mp3'].name} ({b['chapter']} p{b['p_start']}-{b['p_end']}, {len(b['text'])} chars)")
        return

    if not bundles:
        print("Nothing to do (all target MP3 bundles already exist).")
        return

    if args.mode == "direct":
        run_direct(
            bundles,
            model=args.model,
            voice=args.voice,
            style=args.style,
            bitrate=args.bitrate,
            wav_dir=wav_dir,
        )
    elif args.mode == "batch-submit":
        manifest_path = args.manifest or (args.out_dir / "batch_manifest.json")
        run_batch_submit(
            bundles,
            out_dir=args.out_dir,
            model=args.model,
            voice=args.voice,
            style=args.style,
            manifest_path=manifest_path,
        )


if __name__ == "__main__":
    main()
