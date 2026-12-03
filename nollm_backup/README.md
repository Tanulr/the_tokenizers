# IngrediWise: backup build (no LLM by default)

A terminal tool that checks a product's ingredients (food, skincare, makeup, or everyday products) against a personal profile and flags tree-nut ingredients, fragrance, and common irritants. It explains each flag in plain language. It never calls a product "safe".

## Setup

```bash
cd nollm_backup
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Photo scanning is free by default: it uses Tesseract OCR on your machine. Install it once:

```bash
brew install tesseract        # macOS. Windows: https://github.com/UB-Mannheim/tesseract/wiki
```

`--photo-ai` reads the photo with Claude vision instead. It's more accurate on small or curved print, costs about 1–2¢ per photo, and needs `ANTHROPIC_API_KEY`.

## Use

```bash
.venv/bin/python cli.py --list-profiles
.venv/bin/python cli.py --barcode 3017620422003                      # Open Food Facts, then Open Beauty Facts
.venv/bin/python cli.py --photo label.jpg --category skin            # free local OCR
.venv/bin/python cli.py --photo-ai label.jpg                         # Claude vision (paid)
.venv/bin/python cli.py --text "Water, Prunus Amygdalus Dulcis Oil, Parfum" --category skin --all-profiles -v
.venv/bin/python cli.py                                              # interactive prompts
.venv/bin/python eval.py -v                                          # 20 products x 4 profiles, recall table
```

`-v` shows the full ingredient translation (label name → plain name, match method, tags) and source links. `--all-profiles` shows how the same product is flagged for each profile.

## How it works

```
barcode → OFF/OBF lookup ┐
photo   → Claude vision  │  (--photo-ai)
photo   → Tesseract OCR  ├→ parse → match (exact → phrase → RapidFuzz → unknown) → rules × profile → template explanation
paste   ─────────────────┘
```

| File | What it holds |
|---|---|
| `pipeline.py` | Plain functions: `lookup_barcode`, `extract_with_ocr`, `extract_from_photo`, `parse`, `match_all`, `apply_rules`, `assess` |
| `cli.py` | Terminal front end |
| `kb.json` | Ingredients with synonyms/INCI names, tags, evidence, and source URLs. Untagged entries are "known neutral" |
| `profiles.json` | 4 demo profiles: nut + eczema, nut only, eczema only, none |
| `ocr.py`, `ocr_eval.py` | Photo preprocessing + Tesseract; OCR benchmark on generated photos |
| `eval.py`, `eval_products.json` | 20 hand-written representative labels with expected flags |

**Severity:** *confirmed* means a listed tree-nut ingredient. *caution* means fragrance or an irritant, for eczema. *uncertain* covers "may contain" statements, undisclosed mixes like "fragrance" or "natural flavors" (for nut allergy), and ingredients not in the reference.

**Safety choices:**
- A fuzzy match only counts when it points to a *flagged* ingredient. A near miss to a harmless ingredient is reported as unrecognized, not quietly accepted.
- Eczema rules are not applied to food.
- When a database's allergen tags disagree with its ingredient text, the product is flagged and the entry is marked as possibly incomplete.

**OCR preprocessing (`ocr.py`):** label print is small, so each photo goes through these steps:
1. On large photos, find the text region cheaply and OCR only that crop. A 12 MP photo takes about 1 s instead of minutes.
2. Fix rotation (EXIF data, then 90/180/270° if needed) and small tilts (±15°).
3. Invert light-on-dark labels.
4. Measure the photo's noise and denoise at native size, before enlarging.
5. Measure the text height and enlarge so letters are about 34 px, then sharpen.
6. Remove shadows and glare by dividing out the background.
7. Read a few variants (plain, adaptive threshold, single-block layout), plus a zoomed crop of the block containing the "Ingredients" heading.

The best read is the one whose words the knowledge base recognizes most. The heading is found even when misread ("NGnEDIENTS"). Badly misread names are matched on distinctive words ("Macadsrnia Ternilolia" → macadamia) and marked "check the label". The cutoff is set where no ordinary ingredients are confused.

`python ocr_eval.py` benchmarks 14 photo conditions × 3 labels. Basic OCR vs preprocessed: ingredient extraction 58% → 89%, correct flags 26/42 → 39/42. The remaining failures are letters of about 6 px, the resolution limit for any OCR.

**OCR tips:** take a sharp, straight-on, well-lit photo of just the ingredient panel. Use `-v` to see exactly what was read. A misread name is either matched by close spelling (with a note) or listed as unrecognized, never silently dropped.

## Upgrade path
1. Wrap the `pipeline.py` functions as LangGraph nodes.
2. Add an LLM pick after fuzzy matching.
3. Replace `_explain` templates with an LLM explanation.
4. Add a verifier agent.
5. Add USDA data and a cache.
