#!/usr/bin/env python3
"""
pdf_audio_to_video.py
─────────────────────
Converts a PDF + audio narration into a YouTube-ready 1920×1080 MP4 video.
Whisper transcribes the audio, page timings are set in find_page_timestamps(),
and ffmpeg stitches everything together.

Usage:
    python3 pdf_audio_to_video.py --pdf path/to/file.pdf --audio URL_or_filepath

Requirements (Python):
    pip install openai-whisper pypdf pdf2image Pillow torch requests

Requirements (Homebrew):
    brew install ffmpeg poppler
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import urllib.request
from pathlib import Path

# ─────────────────────────────────────────────
# 0.  DEPENDENCY CHECKS
# ─────────────────────────────────────────────

def check_python_deps():
    """Verify required Python packages are importable."""
    required = {
        "whisper":    "openai-whisper",
        "pypdf":      "pypdf",
        "pdf2image":  "pdf2image",
        "PIL":        "Pillow",
        "torch":      "torch",
        "requests":   "requests",
    }
    missing = []
    for module, package in required.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(package)

    if missing:
        pkgs = " ".join(missing)
        print("\n❌  Missing Python packages detected.")
        print(f"    Please run:\n\n        pip install {pkgs}\n")
        sys.exit(1)


def check_system_tools():
    """Verify ffmpeg and poppler (pdftoppm) are on PATH."""
    missing = []
    for tool in ("ffmpeg", "pdftoppm"):   # pdftoppm comes with poppler
        if shutil.which(tool) is None:
            missing.append(tool)

    if missing:
        print("\n❌  Missing system tools:", ", ".join(missing))
        print("    Please run:\n\n        brew install ffmpeg poppler\n")
        sys.exit(1)


# Run checks immediately at import-time so the user sees friendly messages
# before any heavy imports.
check_python_deps()
check_system_tools()

# ─────────────────────────────────────────────
# Heavy imports (only after checks pass)
# ─────────────────────────────────────────────
import whisper                        # noqa: E402
import requests                       # noqa: E402
from pypdf import PdfReader           # noqa: E402
from pdf2image import convert_from_path  # noqa: E402
from PIL import Image                 # noqa: E402


# ─────────────────────────────────────────────
# 1.  HELPERS
# ─────────────────────────────────────────────

def step(msg: str):
    """Pretty-print a progress step."""
    print(f"\n{'─'*60}")
    print(f"  {msg}")
    print(f"{'─'*60}")


def info(msg: str):
    print(f"    ℹ  {msg}")


def ok(msg: str):
    print(f"    ✅  {msg}")


def warn(msg: str):
    print(f"    ⚠️   {msg}")


# ─────────────────────────────────────────────
# 2.  AUDIO ACQUISITION
# ─────────────────────────────────────────────

def acquire_audio(audio_arg: str, tmp_dir: str) -> str:
    """Return a local file path to the audio, downloading if necessary."""
    if audio_arg.startswith("http://") or audio_arg.startswith("https://"):
        step("Downloading audio file…")
        # Try to derive a sensible filename from the URL
        url_path = audio_arg.split("?")[0]          # strip query params
        filename = os.path.basename(url_path) or "audio_download.mp3"
        dest = os.path.join(tmp_dir, filename)
        info(f"URL  : {audio_arg}")
        info(f"Saving to: {dest}")

        try:
            response = requests.get(audio_arg, stream=True, timeout=60)
            response.raise_for_status()
            total = int(response.headers.get("content-length", 0))
            downloaded = 0
            with open(dest, "wb") as f:
                for chunk in response.iter_content(chunk_size=1024 * 256):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = downloaded / total * 100
                        print(f"\r    Downloading… {pct:.1f}%", end="", flush=True)
            print()  # newline after progress
        except Exception as exc:
            print(f"\n❌  Could not download audio: {exc}")
            sys.exit(1)

        ok(f"Audio downloaded ({downloaded / 1_048_576:.1f} MB)")
        return dest
    else:
        # Local file
        path = os.path.expanduser(audio_arg)
        if not os.path.isfile(path):
            print(f"\n❌  Audio file not found: {path}")
            sys.exit(1)
        ok(f"Using local audio: {path}")
        return path


# ─────────────────────────────────────────────
# 3.  PDF TEXT EXTRACTION
# ─────────────────────────────────────────────

def extract_pdf_text(pdf_path: str) -> list:
    """Return a list of text strings, one per page."""
    step("Extracting text from PDF…")
    reader = PdfReader(pdf_path)
    num_pages = len(reader.pages)
    info(f"PDF has {num_pages} pages")
    texts = []
    for i, page in enumerate(reader.pages):
        t = page.extract_text() or ""
        texts.append(t.strip())
    ok(f"Text extracted from {num_pages} pages")
    return texts


# ─────────────────────────────────────────────
# 4.  WHISPER TRANSCRIPTION
# ─────────────────────────────────────────────

def transcribe_audio(audio_path: str) -> dict:
    """
    Run Whisper on the audio and return the full result dict,
    which includes word-level or segment-level timestamps.
    """
    step("Transcribing audio with Whisper (this may take a few minutes)…")
    info("Loading Whisper model 'base' — will be downloaded on first run (~150 MB)")
    model = whisper.load_model("base")
    ok("Model loaded")

    info("Starting transcription…")
    t0 = time.time()
    result = model.transcribe(
        audio_path,
        verbose=False,
        word_timestamps=True,    # enables word-level timing
        language="en",
    )
    elapsed = time.time() - t0
    ok(f"Transcription complete in {elapsed:.1f}s  ({len(result['segments'])} segments found)")
    return result


# ─────────────────────────────────────────────
# 5.  PAGE TIMESTAMP DETECTION
# ─────────────────────────────────────────────

def _clean(text: str) -> str:
    """Lowercase, collapse whitespace, remove punctuation noise."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _extract_ngrams(text: str, n: int = 6) -> list:
    """Return all overlapping n-grams (word sequences) from text."""
    words = text.split()
    return [" ".join(words[i:i+n]) for i in range(len(words) - n + 1)]


def find_page_timestamps(whisper_result, page_texts, audio_duration):
    step("Using your hardcoded timestamps…")
    hardcoded = [
        0,     # Page 1 (example timings in seconds, edit per recording)
        30,    # Page 2
        90,    # Page 3
    ]
    n = len(page_texts)
    timestamps = []
    for i in range(n):
        if i < len(hardcoded):
            timestamps.append(float(hardcoded[i]))
        else:
            timestamps.append(audio_duration + (i - len(hardcoded) + 1))
    for i, t in enumerate(timestamps):
        mins, secs = divmod(int(t), 60)
        info(f"  Page {i+1:>3} starts at {mins}m {secs:02d}s")
    ok(f"Timestamps set for {n} pages")
    return timestamps



# ─────────────────────────────────────────────
# 6.  PDF → IMAGES
# ─────────────────────────────────────────────

def render_pdf_pages(pdf_path: str, tmp_dir: str) -> list:
    """Render each PDF page to a 1920×1080 PNG image."""
    step("Rendering PDF pages to images…")
    images_dir = os.path.join(tmp_dir, "pages")
    os.makedirs(images_dir, exist_ok=True)

    info("Converting PDF pages at 200 DPI…")
    pages = convert_from_path(pdf_path, dpi=200)
    info(f"Got {len(pages)} rendered pages")

    target_w, target_h = 1920, 1080
    paths = []

    for i, img in enumerate(pages):
        # Fit page inside 1920×1080 with black letterbox/pillarbox
        img_w, img_h = img.size
        scale = min(target_w / img_w, target_h / img_h)
        new_w = int(img_w * scale)
        new_h = int(img_h * scale)
        resized = img.resize((new_w, new_h), Image.LANCZOS)

        canvas = Image.new("RGB", (target_w, target_h), (0, 0, 0))
        offset_x = (target_w - new_w) // 2
        offset_y = (target_h - new_h) // 2
        canvas.paste(resized, (offset_x, offset_y))

        out_path = os.path.join(images_dir, f"page_{i+1:04d}.png")
        canvas.save(out_path, "PNG")
        paths.append(out_path)

        if (i + 1) % 5 == 0 or (i + 1) == len(pages):
            print(f"\r    Rendered {i+1}/{len(pages)} pages…", end="", flush=True)

    print()
    ok(f"All {len(pages)} pages rendered to 1920×1080 PNG")
    return paths


# ─────────────────────────────────────────────
# 7.  AUDIO DURATION
# ─────────────────────────────────────────────

def get_audio_duration(audio_path: str) -> float:
    """Use ffprobe to get audio duration in seconds."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        audio_path,
    ]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT)
        import json
        data = json.loads(out)
        return float(data["format"]["duration"])
    except Exception as exc:
        warn(f"Could not determine audio duration via ffprobe ({exc}). Estimating from Whisper.")
        return 0.0


# ─────────────────────────────────────────────
# 8.  BUILD VIDEO WITH FFMPEG
# ─────────────────────────────────────────────

def build_video(
    page_image_paths: list,
    page_timestamps: list,
    audio_path: str,
    audio_duration: float,
    output_path: str,
    tmp_dir: str,
):
    """
    Use ffmpeg's concat demuxer to build the final MP4.
    Each image is displayed for the duration between its timestamp
    and the next page's timestamp.
    """
    step("Building MP4 video with ffmpeg…")

    n = len(page_image_paths)
    assert n == len(page_timestamps), "Mismatch between pages and timestamps"

    # Build the concat input file
    concat_path = os.path.join(tmp_dir, "concat.txt")
    with open(concat_path, "w") as f:
        for i, (img_path, ts) in enumerate(zip(page_image_paths, page_timestamps)):
            if i + 1 < n:
                duration = page_timestamps[i + 1] - ts
            else:
                # Last page: hold until end of audio
                duration = max(0.1, audio_duration - ts)
            # ffmpeg concat wants forward-slash paths and no special chars in duration
            duration = max(0.1, round(duration, 3))
            f.write(f"file '{img_path}'\n")
            f.write(f"duration {duration:.3f}\n")
        # ffmpeg concat demuxer quirk: repeat last file with no duration
        f.write(f"file '{page_image_paths[-1]}'\n")

    info(f"Concat list written ({n} entries)")
    info(f"Output: {output_path}")

    # ── ffmpeg command ────────────────────────────────────────────────────
    # -f concat            : use concat demuxer
    # -safe 0              : allow absolute paths
    # -i concat.txt        : slide images
    # -i audio             : audio track
    # -c:v libx264         : H.264 video (YouTube-compatible)
    # -preset slow         : good quality/size balance
    # -crf 18              : visually lossless (lower = better, 18 is excellent)
    # -pix_fmt yuv420p     : required for broad player compatibility
    # -c:a aac -b:a 192k   : AAC audio at 192 kbps (YouTube recommended)
    # -shortest            : stop when shorter stream ends (avoids silence tail)
    # -movflags +faststart : moov atom at front → instant play on YouTube
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", concat_path,
        "-i", audio_path,
        "-c:v", "libx264",
        "-preset", "slow",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        output_path,
    ]

    info("Running ffmpeg (encoding may take a minute or two)…")
    try:
        result = subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        print("\n❌  ffmpeg failed. Output:\n")
        print(exc.output[-3000:])  # last 3000 chars
        sys.exit(1)

    size_mb = os.path.getsize(output_path) / 1_048_576
    ok(f"Video created!  Size: {size_mb:.1f} MB")


# ─────────────────────────────────────────────
# 9.  MAIN
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Convert PDF + audio narration → YouTube-ready MP4",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              python3 pdf_audio_to_video.py --pdf document.pdf --audio narration.mp3
              python3 pdf_audio_to_video.py --pdf document.pdf --audio https://example.com/audio.mp3
        """),
    )
    parser.add_argument("--pdf",   required=True, help="Path to the PDF file")
    parser.add_argument("--audio", required=True, help="Local path or URL to the audio file")
    parser.add_argument("--output", default=None,  help="Output MP4 path (optional; auto-generated if omitted)")
    args = parser.parse_args()

    # ── Resolve PDF path ─────────────────────────────────────────────────
    pdf_path = os.path.expanduser(args.pdf)
    if not os.path.isfile(pdf_path):
        print(f"\n❌  PDF file not found: {pdf_path}")
        sys.exit(1)

    # ── Determine output path ────────────────────────────────────────────
    pdf_stem = Path(pdf_path).stem
    pdf_dir  = Path(pdf_path).parent
    if args.output:
        output_path = os.path.expanduser(args.output)
    else:
        output_path = str(pdf_dir / f"{pdf_stem}_video.mp4")

    print("\n" + "═"*60)
    print("  📖  PDF → YouTube Video Converter")
    print("═"*60)
    print(f"  PDF    : {pdf_path}")
    print(f"  Audio  : {args.audio}")
    print(f"  Output : {output_path}")
    print("═"*60)

    # ── Work in a temp directory that auto-cleans on exit ────────────────
    with tempfile.TemporaryDirectory(prefix="pdf_video_") as tmp_dir:

        # Step 1 — Acquire audio
        audio_path = acquire_audio(args.audio, tmp_dir)

        # Step 2 — Get audio duration
        step("Measuring audio duration…")
        audio_duration = get_audio_duration(audio_path)
        if audio_duration > 0:
            mins, secs = divmod(int(audio_duration), 60)
            ok(f"Audio duration: {mins}m {secs}s  ({audio_duration:.1f}s)")
        else:
            warn("Could not measure duration — will use Whisper result length")

        # Step 3 — Extract PDF text
        page_texts = extract_pdf_text(pdf_path)

        # Step 4 — Transcribe audio
        whisper_result = transcribe_audio(audio_path)

        # Use Whisper duration as fallback
        if audio_duration <= 0:
            segs = whisper_result.get("segments", [])
            audio_duration = segs[-1]["end"] if segs else 1800.0
            ok(f"Estimated audio duration from Whisper: {audio_duration:.1f}s")

        # Step 5 — Match pages to timestamps
        page_timestamps = find_page_timestamps(
            whisper_result,
            page_texts,
            audio_duration,
        )

        # Step 6 — Render PDF pages to images
        page_image_paths = render_pdf_pages(pdf_path, tmp_dir)

        # Safety check: make sure page counts align
        if len(page_image_paths) != len(page_timestamps):
            # Trim or pad timestamps to match image count
            n_img = len(page_image_paths)
            if len(page_timestamps) > n_img:
                page_timestamps = page_timestamps[:n_img]
            else:
                last = page_timestamps[-1] if page_timestamps else 0
                step_size = (audio_duration - last) / max(1, n_img - len(page_timestamps))
                while len(page_timestamps) < n_img:
                    last += step_size
                    page_timestamps.append(last)

        # Step 7 — Build the video
        build_video(
            page_image_paths,
            page_timestamps,
            audio_path,
            audio_duration,
            output_path,
            tmp_dir,
        )

    # ── Done ─────────────────────────────────────────────────────────────
    print("\n" + "═"*60)
    print("  🎉  All done!")
    print(f"  📹  Your video is ready:")
    print(f"      {output_path}")
    print("═"*60 + "\n")


if __name__ == "__main__":
    main()
