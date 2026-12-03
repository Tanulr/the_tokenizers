"""Terminal front end for IngrediWise.

  python cli.py --barcode 3017620422003
  python cli.py --photo label.jpg --profile nut_only   # free local OCR (Tesseract)
  python cli.py --photo-ai label.jpg                    # Claude vision (needs API key)
  python cli.py --text "Water, Prunus Amygdalus Dulcis Oil, Parfum" --category skin
  python cli.py                      # interactive: prompts for input
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pipeline as P

USE_COLOR = sys.stdout.isatty()
COLORS = {"confirmed": "31", "caution": "33", "uncertain": "36", "bold": "1", "dim": "2"}
ICONS = {"confirmed": "✖ CONFIRMED", "caution": "▲ CAUTION", "uncertain": "? UNCERTAIN"}


def c(text: str, style: str) -> str:
    return f"\033[{COLORS[style]}m{text}\033[0m" if USE_COLOR else text


def render(r: P.Result, elapsed: float, verbose: bool) -> None:
    prof = P.PROFILES[r.profile_id]
    print()
    print(c(f"{r.product.name}", "bold") + c(f"  [{r.product.source}, {r.product.category}]", "dim"))
    print(c(f"Profile: {prof['name']}", "dim"))
    print()
    top = next((f.severity for f in r.flags), None)
    print(c(r.summary, top or "bold"))
    for w in r.product.warnings:
        print(c(f"! {w}", "caution"))

    real = [f for f in r.flags if f.condition != "unrecognized"]
    unknown = [f for f in r.flags if f.condition == "unrecognized"]
    if real:
        print()
        for f in real:
            print(f"  {c(ICONS[f.severity], f.severity)}  {f.explanation}")
            if verbose and f.match and f.match.entry_id:
                for url in P.source_urls(f.match.entry_id):
                    print(c(f"      source: {url}", "dim"))
    if unknown:
        names = ", ".join(f.match.raw for f in unknown)
        print()
        print(f"  {c(ICONS['uncertain'], 'uncertain')}  Not in our reference, could not be checked ({len(unknown)}): {names}")

    if verbose:
        print()
        print(c("Ingredient translation:", "bold"))
        for m in r.matches:
            if m.entry_id:
                e = P.ENTRIES[m.entry_id]
                tags = ", ".join(e["tags"]) or "-"
                mc = " (may contain)" if m.may_contain else ""
                print(f"  {m.raw:<45} → {e['name']}{mc}  " + c(f"[{m.method}; {tags}]", "dim"))
            else:
                print(f"  {m.raw:<45} → " + c("unrecognized", "uncertain"))
    print()
    print(c(f"Assessed in {elapsed:.2f}s. This is an ingredient check, not medical advice; "
            "always read the physical label.", "dim"))


def get_product(args) -> P.Product:
    if args.barcode:
        return P.lookup_barcode(args.barcode)
    if args.photo:
        return P.extract_with_ocr(Path(args.photo).expanduser().read_bytes())
    if args.photo_ai:
        return P.extract_from_photo(Path(args.photo_ai).expanduser().read_bytes())
    if args.text:
        return P.from_text(args.text, category=args.category)
    # Interactive
    print("Scan by: [1] barcode  [2] label photo (free OCR)  [3] paste ingredients  [4] label photo (Claude)")
    choice = input("> ").strip()
    if choice == "1":
        return P.lookup_barcode(input("Barcode: "))
    if choice in ("2", "4"):
        data = Path(input("Photo path: ").strip().strip("'\"")).expanduser().read_bytes()
        product = P.extract_with_ocr(data) if choice == "2" else P.extract_from_photo(data)
        cat = input("Category (food / skin / unknown) [unknown]: ").strip() or "unknown"
        if product.category == "unknown":
            product.category = cat
        return product
    cat = input("Category (food / skin / unknown) [unknown]: ").strip() or "unknown"
    return P.from_text(input("Paste ingredients: "), category=cat)


def main() -> int:
    ap = argparse.ArgumentParser(description="IngrediWise: personalized ingredient check")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--barcode")
    src.add_argument("--photo", help="label photo, read with free local OCR (Tesseract)")
    src.add_argument("--photo-ai", help="label photo, read with one Claude vision call (needs API key)")
    src.add_argument("--text", help="ingredient list text")
    ap.add_argument("--category", choices=["food", "skin", "unknown"], default="unknown",
                    help="for --text / --photo: food skips skin-only rules")
    ap.add_argument("--profile", default="nut_eczema", choices=list(P.PROFILES))
    ap.add_argument("--all-profiles", action="store_true", help="show the same product for every profile")
    ap.add_argument("-v", "--verbose", action="store_true", help="show ingredient translation and sources")
    ap.add_argument("--list-profiles", action="store_true")
    args = ap.parse_args()

    if args.list_profiles:
        for pid, p in P.PROFILES.items():
            print(f"{pid:<12} {p['name']}")
        return 0
    try:
        t0 = time.perf_counter()
        product = get_product(args)
        if product.category == "unknown" and args.category != "unknown":
            product.category = args.category
        profiles = list(P.PROFILES) if args.all_profiles else [args.profile]
        for pid in profiles:
            result = P.assess(product, pid)
            render(result, time.perf_counter() - t0, args.verbose)
    except P.PipelineError as e:
        print(c(f"Error: {e}", "confirmed"), file=sys.stderr)
        return 1
    except (FileNotFoundError, IsADirectoryError) as e:
        print(c(f"Error: {e}", "confirmed"), file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
