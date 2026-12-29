# Audio Visual Converter

Turns a PDF and an audio narration into a 1920x1080 MP4 for YouTube.
Pages change at timestamps set in the script.

**Status:** the main script is not in this repository yet. `gradient_background.py` holds the background styling step.

**Tools:** Python, openai-whisper, pdf2image, Pillow, numpy, ffmpeg, poppler

```bash
brew install ffmpeg poppler
pip3 install openai-whisper pypdf pdf2image Pillow torch requests numpy
```

**Output:** H.264 video (CRF 18) with AAC 192kbps audio.
