"""Local label-photo extraction with Tesseract OCR (backup mode; also the fallback in agent mode)."""
from __future__ import annotations

import io
import re
import shutil
import sys

from ingrediwise.kb.load_kb import get_kb, norm
from ingrediwise.schemas import ExtractedLabel
from ingrediwise.tools.parse import STOP_RE, parse_ingredients, split_top_level

GOOD_ENOUGH = 110  # heading + ~5 recognized items + decent confidence: stop trying more variants


class ExtractionError(Exception):
    pass


def ocr_section(text: str) -> tuple[str, bool]:
    """Ingredient section of OCR text, using the OCR-tolerant heading finder ("INGREDlENTS")."""
    from ingrediwise.tools import ocr
    span = ocr.find_heading(text)
    section = text[span[1]:] if span else text
    stop = STOP_RE.search(section)
    if stop:
        section = section[: stop.start() + 1]
    section = re.sub(r"(\w)-\n\s*([a-z])", r"\1\2", section)
    section = re.sub(r"\s*[•·●▪]\s*", ", ", section)
    section = re.sub(r"\s+", " ", section).strip(" .:;")
    return section, span is not None


def _score(text: str, conf: float) -> float:
    kb = get_kb()
    section, found = ocr_section(text)
    items = split_top_level(section)[:60]
    hits = sum(1 for it in items if kb.ids_for(norm(it)) or any(rx.search(norm(it)) for _, rx in kb.phrase_res[:400]))
    return 50 * found + 8 * hits - 2 * (len(items) - hits) + 0.3 * conf


def extract_with_ocr(image_bytes: bytes) -> tuple[ExtractedLabel, str, list[str]]:
    """Returns (label, raw section text, warnings). Raises ExtractionError with a user-facing hint."""
    if sys.platform == 'win32' and not shutil.which('tesseract'):
        return _extract_windows(image_bytes)
    try:
        from ingrediwise.tools import ocr
    except ImportError as e:
        raise ExtractionError("OCR needs opencv-python-headless, numpy and pytesseract (pip install -r requirements.txt).") from e
    from PIL import Image
    try:
        Image.open(io.BytesIO(image_bytes)).verify()
    except Exception as e:
        raise ExtractionError("Could not read that file as an image (JPEG, PNG, WebP).") from e
    try:
        r = ocr.ocr_best(image_bytes, _score, GOOD_ENOUGH)
    except ocr.pytesseract.TesseractNotFoundError as e:
        raise ExtractionError("Tesseract is not installed. Run: brew install tesseract") from e

    section, heading = ocr_section(r.text)
    if not heading and r.conf < 60:
        raise ExtractionError(
            f"Could not read an ingredient list (no 'Ingredients' heading, {r.conf:.0f}% OCR confidence). "
            "Take a close-up of just the ingredient panel, or paste the ingredients.")
    items, traces = parse_ingredients(section)
    if len(items) < 2:
        raise ExtractionError("No ingredient list found in the photo. Try a sharper, straight-on shot, or paste the text.")
    warnings = []
    if not heading:
        warnings.append("No 'Ingredients' heading found, so all text in the photo was analyzed.")
    if r.conf < 70:
        warnings.append(f"OCR confidence is low ({r.conf:.0f}%); some ingredients may be misread or missing.")
    label = ExtractedLabel(ingredients=items, traces=traces, confidence=round(min(1.0, r.conf / 100), 2))
    return label, section, warnings


def _extract_windows(image_bytes: bytes) -> tuple[ExtractedLabel, str, list[str]]:
    from ingrediwise.tools.windows_ocr import read_text
    try:
        raw = read_text(image_bytes)
    except Exception as exc:
        raise ExtractionError('Could not read the photo with Windows OCR. Use a clear ingredient close-up or paste the ingredients.') from exc
    section, heading = ocr_section(raw)
    items, traces = parse_ingredients(section)
    if len(items) < 2:
        raise ExtractionError('No ingredient list found. Use a clear ingredient close-up or paste the ingredients.')
    warnings = ['Read with Windows OCR, which does not provide confidence scores. Check the extracted ingredients against the image.']
    if not heading:
        warnings.append("No 'Ingredients' heading found, so all text in the photo was analyzed.")
    # Conservative sentinel, not a measured OCR accuracy or confidence score.
    label = ExtractedLabel(ingredients=items,traces=traces,confidence=0.5)
    return label, section, warnings
