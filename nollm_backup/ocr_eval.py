"""Benchmark OCR extraction on synthetic phone-photo problems.

Generates labels with known ingredient lists, applies one distortion each
(tilt, shadow, glare, low contrast, noise, dark background, sideways, ...),
and measures how many ingredients come back correctly and whether the key
flags survive. Compares the basic OCR path against the preprocessing path.

  python ocr_eval.py            # summary
  python ocr_eval.py -v         # per-image detail
  python ocr_eval.py --save DIR # also write the test images to DIR
"""
from __future__ import annotations

import io
import sys
import textwrap
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from rapidfuzz import fuzz

import ocr
import pipeline as P

FONT = "/System/Library/Fonts/Helvetica.ttc"

LABELS = {
    "lotion": ("Daily Moisture Body Lotion",
               ["Water (Aqua)", "Prunus Amygdalus Dulcis (Sweet Almond) Oil", "Glycerin", "Cetearyl Alcohol",
                "Dimethicone", "Parfum (Fragrance)", "Linalool", "Limonene", "Phenoxyethanol", "Methylisothiazolinone"],
               {"tree_nut_allergy": "confirmed", "eczema": "caution"}),
    "granola": ("Honey Almond Granola Bar",
                ["Whole grain oats", "cane sugar", "almonds", "canola oil", "rice flour", "honey", "salt",
                 "soy lecithin", "natural flavor"],
                {"tree_nut_allergy": "confirmed"}),
    "shampoo": ("Fresh Citrus Shampoo",
                ["Aqua", "Sodium Lauryl Sulfate", "Cocamidopropyl Betaine", "Sodium Chloride", "Citric Acid",
                 "Parfum", "Limonene", "Macadamia Ternifolia Seed Oil", "DMDM Hydantoin"],
                {"tree_nut_allergy": "confirmed", "eczema": "caution"}),
}


def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:  # non-macOS
        return ImageFont.load_default(size)


def render(title: str, ingredients: list[str], text_px: int = 26, fg=0, bg=255) -> Image.Image:
    body = "INGREDIENTS: " + ", ".join(ingredients) + "."
    lines = textwrap.wrap(body, 60)
    f, fb = _font(text_px), _font(int(text_px * 1.5))
    lh = int(text_px * 1.3)
    w, h = int(text_px * 36), int(text_px * 3 + lh * (len(lines) + 4))
    im = Image.new("L", (w, h), bg)
    d = ImageDraw.Draw(im)
    d.text((text_px, text_px // 2), title, font=fb, fill=fg)
    y = int(text_px * 2.6)
    for line in lines:
        d.text((text_px, y), line, font=f, fill=fg)
        y += lh
    d.text((text_px, y + lh), "DIRECTIONS: Use daily. Distributed by Example Co.", font=f, fill=fg)
    return im.convert("RGB")


def _arr(im):
    return np.asarray(im.convert("RGB")).astype(np.float32)


def _img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def shadow(im):  # dark gradient across the label (hand / phone shadow)
    a = _arr(im)
    ramp = np.linspace(0.28, 1.0, a.shape[1])[None, :, None]
    return _img(a * ramp)


def glare(im):  # bright hot-spot from a shiny bottle
    a = _arr(im)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[:h, :w]
    spot = np.exp(-(((xx - w * 0.6) ** 2) / (2 * (w * 0.18) ** 2) + ((yy - h * 0.5) ** 2) / (2 * (h * 0.25) ** 2)))
    return _img(a + 170 * spot[..., None])


def low_contrast(im):
    return _img(_arr(im) * 0.30 + 150)


def noisy(im):  # sensor noise + blur + heavy JPEG, at phone-ish resolution
    rng = np.random.default_rng(0)
    a = _arr(im) + rng.normal(0, 28, _arr(im).shape)
    out = _img(a).filter(ImageFilter.GaussianBlur(1.0))
    out = out.resize((out.width * 7 // 10, out.height * 7 // 10))
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=45)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def tilt(im):
    return im.rotate(8, expand=True, fillcolor=(255, 255, 255))


def sideways(im):
    return im.rotate(90, expand=True)


def dark_bg(im):  # light text on a dark label
    return Image.eval(im, lambda v: 255 - v)


def small(im):  # label shot from arm's length: letters ~12 px tall
    return im.resize((im.width * 45 // 100, im.height * 45 // 100), Image.BILINEAR)


def tiny(im):  # fine print on a full-package photo: letters ~8 px tall
    return im.resize((im.width * 30 // 100, im.height * 30 // 100), Image.BILINEAR)


def tiny_noisy(im):  # fine print + phone noise/JPEG
    return noisy(im.resize((im.width * 42 // 100, im.height * 42 // 100), Image.BILINEAR))


def in_scene(im):  # small label inside a large busy photo (most of the frame is not the label)
    rng = np.random.default_rng(1)
    lab = im.resize((im.width * 40 // 100, im.height * 40 // 100), Image.BILINEAR)
    scene = rng.integers(60, 200, (lab.height * 3, lab.width * 3, 3)).astype(np.uint8)
    scene = Image.fromarray(scene).filter(ImageFilter.GaussianBlur(6))
    scene.paste(lab, (lab.width // 2, lab.height))
    return scene


def phone_12mp(im):  # 4000x3000 photo, label ~1/7 of the width, small print, tilt, shadow, noise, JPEG
    rng = np.random.default_rng(2)
    lab = shadow(tilt(im.resize((im.width * 6 // 10, im.height * 6 // 10), Image.BILINEAR)))
    scene = Image.fromarray(rng.integers(70, 190, (3000, 4000, 3)).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8))
    scene.paste(lab, (1400, 1300))
    a = np.asarray(scene).astype(np.float32) + rng.normal(0, 14, (3000, 4000, 3))
    buf = io.BytesIO()
    _img(a).save(buf, format="JPEG", quality=80)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def combo(im):  # realistic worst case: tilt + shadow + noise
    return noisy(shadow(tilt(im)))


DISTORTIONS = {
    "clean": lambda im: im, "tilt_8deg": tilt, "shadow": shadow, "glare": glare,
    "low_contrast": low_contrast, "noise_blur_jpeg": noisy, "light_on_dark": dark_bg,
    "sideways": sideways, "tilt+shadow+noise": combo,
    "small_text": small, "tiny_text": tiny, "tiny+noise": tiny_noisy, "small_in_scene": in_scene,
    "phone_12mp": phone_12mp,
}


def ingredient_recall(product_text: str, truth: list[str]) -> float:
    items = [P.norm(it) for it in P.split_top_level(product_text)]
    hits = 0
    for t in truth:
        nt = P.norm(t)
        hits += any(fuzz.ratio(nt, it) >= 90 for it in items)
    return hits / len(truth)


def flags_ok(product: P.Product, expect: dict) -> bool:
    res = P.assess(product, "nut_eczema")
    rank = {"confirmed": 3, "caution": 2, "uncertain": 1}
    for cond, sev in expect.items():
        got = max((rank[f.severity] for f in res.flags if f.condition == cond), default=0)
        if got < rank[sev]:
            return False
    return True


def run(mode: str, cases, verbose: bool):
    rows = []
    for (dname, lname), data in cases:
        _, truth, expect = LABELS[lname]
        t0 = time.perf_counter()
        try:
            product = P.extract_with_ocr(data, mode=mode)
            product.category = "skin" if lname != "granola" else "food"
            rec, ok, err = ingredient_recall(product.ingredients_text, truth), flags_ok(product, expect), ""
        except P.PipelineError as e:
            rec, ok, err = 0.0, False, str(e)[:60]
        rows.append((dname, lname, rec, ok, time.perf_counter() - t0, err))
        if verbose:
            print(f"  [{mode:<5}] {dname:<18} {lname:<8} ingredients {rec:4.0%}  flags {'OK ' if ok else 'MISS'}"
                  f"  {rows[-1][4]:.1f}s {err}")
    return rows


def main() -> int:
    verbose = "-v" in sys.argv
    save = sys.argv[sys.argv.index("--save") + 1] if "--save" in sys.argv else None
    cases = []
    for lname, (title, ingr, _) in LABELS.items():
        base = render(title, ingr)
        for dname, fn in DISTORTIONS.items():
            im = fn(base)
            buf = io.BytesIO()
            im.save(buf, format="JPEG" if dname == "phone_12mp" else "PNG", quality=85)
            cases.append(((dname, lname), buf.getvalue()))
            if save:
                Path(save).mkdir(parents=True, exist_ok=True)
                im.save(Path(save) / f"{lname}_{dname}.png")

    results = {m: run(m, cases, verbose) for m in ("basic", "full")}
    print(f"\n{len(cases)} images ({len(LABELS)} labels x {len(DISTORTIONS)} conditions)\n")
    print(f"{'condition':<20} {'basic: ingr / flags':>22} {'preprocessed: ingr / flags':>28}")
    for dname in DISTORTIONS:
        cells = []
        for m in ("basic", "full"):
            rs = [r for r in results[m] if r[0] == dname]
            cells.append(f"{np.mean([r[2] for r in rs]):4.0%} / {sum(r[3] for r in rs)}/{len(rs)}")
        print(f"{dname:<20} {cells[0]:>22} {cells[1]:>28}")
    for m in ("basic", "full"):
        rs = results[m]
        print(f"\n{m:<6} overall: ingredient extraction {np.mean([r[2] for r in rs]):.1%}, "
              f"flags correct {sum(r[3] for r in rs)}/{len(rs)}, "
              f"median {sorted(r[4] for r in rs)[len(rs) // 2]:.1f}s, max {max(r[4] for r in rs):.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
