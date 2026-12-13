"""IngrediWise in the terminal.

    python -m ingrediwise.cli --text "Water, Parfum, Prunus Amygdalus Dulcis Oil" --profile both
    python -m ingrediwise.cli --barcode 3017620422003 --all-profiles
    python -m ingrediwise.cli --photo label.jpg --mode agents
    python -m ingrediwise.cli --onboard          # chat to build and save your own profile (agents)
    python -m ingrediwise.cli                    # interactive menu
"""
from __future__ import annotations

import argparse
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

C = {"red": "\033[31;1m", "amber": "\033[33;1m", "green": "\033[32;1m", "dim": "\033[2m", "bold": "\033[1m",
     "cyan": "\033[36m", "end": "\033[0m"}
if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
    C = {k: "" for k in C}
LEVEL_COLOR = {"CONTAINS": "red", "CAUTION": "amber", "UNCERTAIN": "amber", "TIP": "dim", "CHECK": "amber"}


def paint(text: str, color: str) -> str:
    return f"{C[color]}{text}{C['end']}"


def show(result, verbose: bool = False) -> None:
    p, e = result.product, result.explanation
    title = " - ".join(x for x in [p.brand, p.name] if x) or "Product"
    print(paint(f"\n{title}", "bold") + paint(f"  [{p.source}, {p.category}, profile: {result.profile_name}, "
                                              f"mode: {result.mode}]", "dim"))
    for b in result.banners:
        print(paint(b, "dim"))
    for w in p.warnings:
        print(paint("! " + w, "amber"))
    levels = {f.level for f in result.report.flags}
    color = "red" if "confirmed" in levels else "amber" if levels else "green"
    print(paint(e.headline, color))
    for line in e.per_flag:
        word = line.split(":", 1)[0]
        body = line.split(" Source: ")
        print("  " + paint(word, LEVEL_COLOR.get(word, "bold")) + line[len(word):len(body[0])] +
              (paint("  Source: " + body[1], "dim") if len(body) > 1 else ""))
    for h in e.highlights_text:
        print("  " + paint(h, "green"))
    for i in result.report.info:
        print("  " + paint("INFO: " + i, "cyan"))
    if result.report.unknowns:
        print(paint(f"  Not recognized ({len(result.report.unknowns)}): {', '.join(result.report.unknowns)}", "dim"))
    t = result.totals()
    cloud = any(l.model and l.provider in {'gemini','anthropic','vertex'} for l in result.log)
    cost_note = 'API cost not estimated; provider billing applies' if cloud else 'no paid model API calls'
    print(paint(f"  {t['llm_calls']} LLM calls, {t['input_tokens']}+{t['output_tokens']} tokens, "
                f"{t['latency_ms'] / 1000:.1f}s, {cost_note}", "dim"))
    if verbose:
        print(paint("  ingredients:", "dim"))
        for r in result.resolved:
            print(paint(f"    {r.raw!r} -> {r.canonical_id or 'UNKNOWN'} ({r.method}, {r.confidence:.2f})"
                        f"{' [trace]' if r.is_trace else ''}{' [unverified]' if r.canonical_id and not r.verified else ''}", "dim"))
        print(paint("  log:", "dim"))
        for l in result.log:
            tok = f" {l.input_tokens}+{l.output_tokens} tok" if l.model else ""
            print(paint(f"    {l.node:<14}{l.latency_ms:7.0f} ms{tok}  {l.detail or ''}", "dim"))
        if result.verification and result.verification.issues:
            print(paint(f"  verifier issues: {result.verification.issues}", "dim"))


def scan(args, profile_names: list[str], **inp) -> int:
    from ingrediwise import config
    from ingrediwise.backup_pipeline import InputError
    from ingrediwise.profile_store import get_profile
    mode = args.mode or config.MODE
    if mode == "agents":
        from ingrediwise import graph as engine
    else:
        from ingrediwise import backup_pipeline as engine
    for name in profile_names:
        try:
            result = engine.run(get_profile(name), profile_name=name, category=args.category, **inp)
        except InputError as e:
            print(paint(f"Error: {e}", "red"))
            return 2
        except Exception as e:
            from ingrediwise.llm import LLMUnavailable
            if isinstance(e, LLMUnavailable):
                print(paint(f"Error: {e}\nTip: --mode backup works with no LLM.", "red"))
                return 2
            raise
        if result.product.needs_confirmation:
            ans = input(paint(result.product.needs_confirmation + " [y/N] ", "amber")).strip().lower()
            if ans not in {"y", "yes"}:
                print("OK. Take a photo of the ingredient list, or paste it, for an accurate result.")
                return 1
        show(result, args.verbose)
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(result.model_dump_json(indent=2), encoding='utf-8')
            print(f'Result saved to {args.json_out}')
    return 0


def onboard() -> int:
    from ingrediwise.agents.profile_agent import chat
    from ingrediwise.profile_store import save_profile
    print(paint("Profile setup (type 'quit' to stop). Your messages are not stored; only the confirmed "
                "profile is saved on this computer.", "dim"))
    profile = chat(input, lambda s: print(paint("IngrediWise: ", "cyan") + s))
    if profile is None:
        print("Nothing saved.")
        return 1
    name = input("Name for this profile (e.g. me): ").strip() or "me"
    save_profile(name, profile)
    print(paint(f"Saved. Scan with --profile {name}", "green"))
    return 0


def interactive(args) -> int:
    print(paint("IngrediWise", "bold") + paint(f"  (mode: {args.mode or os.environ.get('MODE', 'backup')})", "dim"))
    print("  1) barcode   2) label photo   3) paste ingredients   4) set up my profile (chat)   q) quit")
    choice = input("> ").strip()
    if choice == "1":
        return scan(args, [args.profile], barcode=input("Barcode: ").strip())
    if choice == "2":
        path = Path(input("Photo path: ").strip().strip("'\"")).expanduser()
        if not path.exists():
            print(paint(f"No such file: {path}", "red"))
            return 2
        return scan(args, [args.profile], image=path.read_bytes())
    if choice == "3":
        print("Paste the ingredients, then press Enter on an empty line:")
        lines = []
        while (line := input()).strip():
            lines.append(line)
        return scan(args, [args.profile], text=" ".join(lines))
    if choice == "4":
        return onboard()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ingrediwise", description="Check a product against an allergy/skin profile.")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--barcode")
    src.add_argument("--photo", type=Path, help="label photo (barcode or ingredient list)")
    src.add_argument("--text", help="pasted ingredient list")
    ap.add_argument("--name", help="product name (helps exposure detection for pasted text)")
    ap.add_argument("--category", choices=["food", "cosmetic", "unknown"], default="unknown")
    ap.add_argument("--profile", default="both")
    ap.add_argument("--all-profiles", action="store_true", help="run every demo profile")
    ap.add_argument("--mode", choices=["backup", "agents"], help="default: $MODE or backup")
    ap.add_argument("--provider", choices=["ollama", "gemini", "anthropic", "vertex", "openai"], help="default: $LLM_PROVIDER or ollama")
    ap.add_argument('--photo-only', action='store_true', help='Read the photo directly; skip barcode/database lookup for image comparisons')
    ap.add_argument('--json-out', type=Path, help='Save full result, extraction source, per-node logs and token usage as JSON')
    ap.add_argument("--web", action="store_true", help="allow the manufacturer-site web lookup (needs SEARXNG_URL)")
    ap.add_argument("--list-profiles", action="store_true")
    ap.add_argument("--onboard", action="store_true", help="chat to build your own profile (needs an LLM)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    if args.json_out and args.all_profiles:
        ap.error('--json-out requires a single --profile')
    if args.photo_only and not args.photo:
        ap.error('--photo-only requires --photo')

    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    if args.web:
        os.environ["IW_WEB_LOOKUP"] = "1"
    from ingrediwise import config
    import importlib
    importlib.reload(config)

    from ingrediwise.profile_store import all_profiles, demo_profiles
    if args.list_profiles:
        from ingrediwise.agents.profile_agent import summary_text
        for n, p in all_profiles().items():
            print(paint(n, "bold"))
            print("  " + summary_text(p).replace("\n", "\n  "))
        return 0
    if args.onboard:
        return onboard()
    names = list(demo_profiles()) if args.all_profiles else [args.profile]
    if args.barcode:
        return scan(args, names, barcode=args.barcode)
    if args.photo:
        if not args.photo.exists():
            print(paint(f"No such file: {args.photo}", "red"))
            return 2
        return scan(args, names, image=args.photo.read_bytes(), name=args.name, photo_only=args.photo_only)
    if args.text:
        return scan(args, names, text=args.text, name=args.name)
    return interactive(args)


if __name__ == "__main__":
    sys.exit(main())
