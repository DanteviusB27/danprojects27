# Audio Visual Converter

Turns a PDF and an audio narration into a 1920x1080 MP4 for YouTube.
Pages change at timestamps set in the script.

`pdf_audio_to_video.py` is the main script and renders pages on a black background. `gradient_background.py` is a separate, optional step for a gradient background.

Set your page timings in `find_page_timestamps()` before running.

**Tools:** Python, openai-whisper, pdf2image, Pillow, numpy, ffmpeg, poppler

```bash
brew install ffmpeg poppler
pip3 install openai-whisper pypdf pdf2image Pillow torch requests numpy
```

**Output:** H.264 video (CRF 18) with AAC 192kbps audio.
