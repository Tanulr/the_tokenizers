"""Windows built-in OCR fallback; temporary images stay in the project data directory."""
from __future__ import annotations

import io
import json
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageOps
from ingrediwise import config


def read_text(image_bytes: bytes) -> str:
    scratch = config.DATA_DIR / 'ocr_tmp'
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='scan-', dir=scratch) as temp:
        path = Path(temp).resolve() / 'input.png'
        with Image.open(io.BytesIO(image_bytes)) as original:
            picture = ImageOps.exif_transpose(original).convert('RGB')
            picture.thumbnail((2400,2400))
            picture.save(path)
        run = subprocess.run(
            ['powershell.exe','-NoProfile','-NonInteractive',
             '-File',str(Path(__file__).with_suffix('.ps1')),'-ImagePath',str(path)],
            capture_output=True, encoding='utf-8', errors='replace', timeout=30,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
        )
        if run.returncode:
            raise RuntimeError('Windows OCR helper could not run. Check PowerShell policy and installed OCR languages, or configure Tesseract.')
        return json.loads(run.stdout.lstrip('\ufeff'))['text']
