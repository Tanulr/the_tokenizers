"""Image preprocessing + Tesseract OCR, tuned for small label print.

Ingredient lists are usually the smallest text on a package, so the core idea is:
measure how tall the text is, enlarge it to the height Tesseract reads best,
clean it up (shadows, glare, noise, tilt, inverted colours), and if an
"Ingredients" heading is found, crop to that block and read it again at higher zoom.

Several cleaned-up versions ("variants") are read and the best one is chosen by
a caller-supplied score (pipeline.py scores by how many words it recognizes).
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import Callable

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps

TARGET_TEXT_PX = 34  # Tesseract is most accurate with capital letters roughly 30-40 px tall
MAX_SIDE = 5000
MAX_PIXELS = 9_000_000  # OCR time grows with pixel count; cap enlarged images
TIME_BUDGET_S = 8.0  # stop trying further variants after this
HEADING_RE = re.compile(r"ingr[eé]?d", re.I)  # exact-ish: "Ingredients", "Ingrédients"
_WORD_RE = re.compile(r"[A-Za-zÀ-ÿ]{6,14}")


def find_heading(text: str) -> tuple[int, int] | None:
    """Span of the 'Ingredients' heading, tolerating OCR misreads like 'NGnEDIENTS' or 'lngredlents'."""
    from rapidfuzz import fuzz

    m = HEADING_RE.search(text)
    if m:
        end = re.match(r"[A-Za-zÀ-ÿ]*\s*[:;.\-]?", text[m.start():])
        return m.start(), m.start() + end.end()
    for w in _WORD_RE.finditer(text):
        word = w.group().lower()
        if fuzz.ratio(word, "ingredients") >= 72 or fuzz.ratio(word, "ingredient") >= 75:
            end = re.match(r"\s*[:;.\-]?", text[w.end():])
            return w.start(), w.end() + end.end()
    return None


def is_heading_word(word: str) -> bool:
    return bool(word) and find_heading(word) is not None


@dataclass
class OcrRead:
    text: str
    conf: float
    variant: str
    score: float = 0.0


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def load_gray(image_bytes: bytes) -> np.ndarray:
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img)  # phone photos are often stored sideways
    return np.asarray(img.convert("L"))


# --------------------------------------------------------------------------
# Text localization: on a big photo, find the label text before running OCR
# --------------------------------------------------------------------------
def find_text_regions(gray: np.ndarray, max_regions: int = 2) -> list[tuple[int, int, int, int]]:
    """Return up to `max_regions` (x0, y0, x1, y1) boxes, in full-resolution pixels, that look like
    blocks of printed text: many short, strong, horizontally aligned edges."""
    f = min(1.0, 1400 / max(gray.shape))
    small = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else gray
    small = cv2.GaussianBlur(small, (3, 3), 0)  # suppress sensor noise, keep letter edges
    grad = cv2.morphologyEx(small, cv2.MORPH_GRADIENT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    _, bw = cv2.threshold(grad, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))  # drop isolated noise specks
    lines = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3)))
    blocks = cv2.dilate(lines, cv2.getStructuringElement(cv2.MORPH_RECT, (25, 15)))
    contours, _ = cv2.findContours(blocks, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    H, W = small.shape
    scored = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w < 40 or h < 15 or w * h > 0.9 * W * H:
            continue
        density = bw[y:y + h, x:x + w].mean() / 255
        if not 0.06 <= density <= 0.6:  # text is neither empty nor solid
            continue
        # Text rows: the edge profile across rows alternates between lines and gaps.
        rows = bw[y:y + h, x:x + w].mean(axis=1)
        striping = float(np.std(rows)) / 255
        scored.append((w * h * striping, (x, y, x + w, y + h)))
    # Merge boxes that touch or nearly touch (one label often splits into several blocks).
    gap = 20
    merged = True
    while merged:
        merged = False
        for i in range(len(scored)):
            for j in range(i + 1, len(scored)):
                (si, a), (sj, b) = scored[i], scored[j]
                if a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]:
                    box = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                    scored[i] = (si + sj, box)
                    scored.pop(j)
                    merged = True
                    break
            if merged:
                break
    scored = [(sc, b) for sc, b in scored if (b[2] - b[0]) * (b[3] - b[1]) <= 0.9 * W * H]
    scored.sort(reverse=True)
    out = []
    for _, (x0, y0, x1, y1) in scored[:max_regions]:
        pad = 12
        out.append((max(0, int((x0 - pad) / f)), max(0, int((y0 - pad) / f)),
                    min(gray.shape[1], int((x1 + pad) / f)), min(gray.shape[0], int((y1 + pad) / f))))
    return out


# --------------------------------------------------------------------------
# Small-text handling: measure text height, then enlarge to the target
# --------------------------------------------------------------------------
def estimate_text_height(gray: np.ndarray) -> float | None:
    """Median height of letter-sized blobs, in pixels (None if nothing letter-like)."""
    small = gray
    f = 1.0
    if gray.shape[1] > 1600:  # measure on a reduced copy for speed
        f = 1600 / gray.shape[1]
        small = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    bw = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 12)
    heights = []
    for inv in (bw, 255 - bw):  # dark-on-light and light-on-dark
        n, _, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=8)
        h, w, area = stats[1:, cv2.CC_STAT_HEIGHT], stats[1:, cv2.CC_STAT_WIDTH], stats[1:, cv2.CC_STAT_AREA]
        ok = (h >= 4) & (h <= 120) & (w <= h * 3) & (w >= 1) & (area >= 6)
        heights.extend(h[ok].tolist())
    if len(heights) < 15:
        return None
    # Letters dominate the blob count; the 60th percentile lands near cap/ascender height.
    return float(np.percentile(heights, 60)) / f


def enlarge_for_ocr(gray: np.ndarray, text_px: float | None, extra: float = 1.0) -> np.ndarray:
    if text_px:
        scale = TARGET_TEXT_PX / text_px
    else:
        scale = 2000 / gray.shape[1]
    scale = float(np.clip(scale * extra, 1.0, 6.0))
    scale = min(scale, MAX_SIDE / max(gray.shape), (MAX_PIXELS / (gray.shape[0] * gray.shape[1])) ** 0.5)
    if scale <= 1.05:
        return gray
    big = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    # Unsharp mask: enlarging blurs edges, this restores stroke contrast.
    blur = cv2.GaussianBlur(big, (0, 0), sigmaX=max(1.0, scale * 0.6))
    return cv2.addWeighted(big, 1.6, blur, -0.6, 0)


# --------------------------------------------------------------------------
# Cleanup steps
# --------------------------------------------------------------------------
def noise_sigma(gray: np.ndarray) -> float:
    """Estimate sensor/JPEG noise (Immerkaer's method): ~0-2 clean, 5+ noisy, 12+ very noisy."""
    k = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float32)
    conv = np.abs(cv2.filter2D(gray.astype(np.float32), -1, k))
    h, w = gray.shape
    return float(np.sqrt(np.pi / 2) * conv[1:-1, 1:-1].sum() / (6 * max(1, (w - 2) * (h - 2))))


def denoise(gray: np.ndarray) -> np.ndarray:
    """Denoise at native size, strength set from the measured noise. Must happen before enlarging,
    otherwise every noise speck gets enlarged and sharpened into a fake letter fragment."""
    sigma = noise_sigma(gray)
    if sigma < 3:
        return gray
    h = float(np.clip(sigma * 1.1, 5, 22))
    return cv2.fastNlMeansDenoising(gray, None, h=h, templateWindowSize=7, searchWindowSize=21)



# --------------------------------------------------------------------------
def flatten_lighting(gray: np.ndarray) -> np.ndarray:
    """Divide out the background brightness: removes shadows and glare gradients."""
    k = max(31, (min(gray.shape) // 12) | 1)
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.GaussianBlur(bg, (0, 0), k / 4)
    flat = cv2.divide(gray, bg, scale=255)
    return cv2.normalize(flat, None, 0, 255, cv2.NORM_MINMAX)


def make_dark_on_light(gray: np.ndarray) -> np.ndarray:
    """Tesseract wants dark text on a light background; invert light-on-dark labels."""
    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return 255 - gray if (otsu > 0).mean() < 0.45 else gray


def deskew(gray: np.ndarray) -> np.ndarray:
    """Find the small rotation (±15°) that makes text lines horizontal."""
    f = min(1.0, 900 / gray.shape[1])
    small = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    bw = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 12)
    h, w = bw.shape
    center = (w / 2, h / 2)

    def sharpness(angle: float) -> float:
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        rows = cv2.warpAffine(bw, m, (w, h), flags=cv2.INTER_NEAREST).sum(axis=1, dtype=np.float64)
        return float(np.var(rows))  # text lines aligned -> strong row peaks/valleys

    coarse = max(np.arange(-15, 15.1, 1.0), key=sharpness)
    best = max(np.arange(coarse - 1, coarse + 1.01, 0.2), key=sharpness)
    if abs(best) < 0.4:
        return gray
    m = cv2.getRotationMatrix2D((gray.shape[1] / 2, gray.shape[0] / 2), best, 1.0)
    return cv2.warpAffine(gray, m, (gray.shape[1], gray.shape[0]), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)


def binarize(gray: np.ndarray, text_px: float) -> np.ndarray:
    block = int(max(15, text_px * 1.5)) | 1  # neighbourhood ~ a letter and a half
    den = cv2.medianBlur(gray, 3)
    return cv2.adaptiveThreshold(den, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block, 12)


# --------------------------------------------------------------------------
# Tesseract
# --------------------------------------------------------------------------
def read(gray: np.ndarray, psm: int = 3) -> tuple[str, float, dict]:
    """One Tesseract pass. Text is rebuilt from word boxes, so there is a single OCR call."""
    data = pytesseract.image_to_data(gray, config=f"--psm {psm} --oem 1", output_type=pytesseract.Output.DICT)
    lines: dict[tuple, list[str]] = {}
    confs = []
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        c = float(data["conf"][i])
        if c >= 0:
            confs.append(c)
    text, prev_block = [], None
    for key in sorted(lines):
        if prev_block is not None and key[0] != prev_block:
            text.append("")
        text.append(" ".join(lines[key]))
        prev_block = key[0]
    return "\n".join(text), (sum(confs) / len(confs) if confs else 0.0), data


def heading_crop(gray: np.ndarray, data: dict) -> np.ndarray | None:
    """Crop the text block that holds the 'Ingredients' heading (plus what follows it)."""
    idx = next((i for i, w in enumerate(data["text"]) if is_heading_word(w or "")), None)
    if idx is None:
        return None
    block = data["block_num"][idx]
    xs, ys, xe, ye = [], [], [], []
    for i, w in enumerate(data["text"]):
        if w.strip() and data["block_num"][i] == block and data["top"][i] >= data["top"][idx] - data["height"][idx]:
            xs.append(data["left"][i]); ys.append(data["top"][i])
            xe.append(data["left"][i] + data["width"][i]); ye.append(data["top"][i] + data["height"][i])
    if not xs:
        return None
    pad = int(data["height"][idx] * 1.5)
    h, w = gray.shape
    x0, y0 = max(0, min(xs) - pad), max(0, min(ys) - pad)
    x1, y1 = min(w, max(xe) + pad), min(h, max(ye) + pad * 4)  # a little extra below for wrapped lines
    if (x1 - x0) * (y1 - y0) > 0.85 * w * h:  # block is the whole image; cropping won't help
        return None
    return gray[y0:y1, x0:x1]


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
def ocr_basic(image_bytes: bytes) -> OcrRead:
    """The original path: grayscale, autocontrast, resize to 1600 px wide."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes)))
    img = ImageOps.autocontrast(img.convert("L"))
    if img.width < 1600:
        s = 1600 / img.width
        img = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
    g = np.asarray(img)
    text, conf, _ = read(g, 3)
    if not find_heading(text):
        t6, c6, _ = read(g, 6)
        if find_heading(t6) or c6 > conf:
            text, conf = t6, c6
    return OcrRead(text, conf, "basic")


def ocr_best(image_bytes: bytes, score: Callable[[str, float], float], good_enough: float = 1e9) -> OcrRead:
    """Try preprocessing variants (cheapest first) and return the highest-scoring read."""
    import time

    t_start = time.perf_counter()
    gray0 = load_gray(image_bytes)
    reads: list[OcrRead] = []

    def out_of_time() -> bool:
        return time.perf_counter() - t_start > TIME_BUDGET_S

    def attempt(g: np.ndarray, name: str, psm: int = 3) -> tuple[OcrRead, dict]:
        text, conf, data = read(g, psm)
        r = OcrRead(text, conf, name, score(text, conf))
        reads.append(r)
        return r, data

    def best() -> OcrRead:
        return max(reads, key=lambda r: r.score)

    def done() -> bool:
        return best().score >= good_enough or out_of_time()

    # Big photos: OCR only the text-like regions (whole image as a last resort).
    sources = [("", gray0)]
    if gray0.shape[0] * gray0.shape[1] > 2_500_000:
        sources = [(f"region{i}/", gray0[y0:y1, x0:x1])
                   for i, (x0, y0, x1, y1) in enumerate(find_text_regions(gray0))] or sources

    for prefix, src in sources:
        for rot in (0, 90, 270, 180):  # upright first; others only if the upright reads fail
            g = np.ascontiguousarray(np.rot90(src, k=rot // 90)) if rot else src
            g = make_dark_on_light(g)
            g = denoise(g)
            text_px = estimate_text_height(g) or 0.0
            g = enlarge_for_ocr(g, text_px or None)
            scaled_px = TARGET_TEXT_PX if text_px else 30.0
            g = deskew(g)
            tag = prefix + (f"rot{rot}/" if rot else "")

            flat = flatten_lighting(g)
            r, data = attempt(flat, f"{tag}flat")
            if not done():
                r2, data2 = attempt(binarize(flat, scaled_px), f"{tag}binary")
                if r2.score > r.score:
                    data = data2
            if not done():
                attempt(flat, f"{tag}flat-psm6", psm=6)

            # Zoom into the ingredient block and read it again, larger.
            if not out_of_time():
                crop = heading_crop(flat, data)
                if crop is not None and crop.size:
                    zoomed = enlarge_for_ocr(crop, scaled_px) if crop.shape[1] < 1200 else crop
                    if zoomed.size * 2.25 < MAX_PIXELS:
                        zoomed = cv2.resize(zoomed, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
                    attempt(zoomed, f"{tag}crop", psm=6)

            if done() or find_heading(best().text):
                break
        if done() or find_heading(best().text):
            break
    return best()
