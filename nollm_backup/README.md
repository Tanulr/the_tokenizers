# IngrediWise: backup build

IngrediWise checks a product's ingredient list against a personal profile, such as a tree-nut allergy or eczema. It tells you which ingredients are a problem and why, in plain language. It works for **food, skincare, makeup, and everyday products** (soap, shampoo, detergent).

It runs in the terminal, and the default setup **uses no AI model and costs nothing**. An AI photo reader is optional.

> IngrediWise is an ingredient check, not medical advice. It never says a product is "safe". Always read the physical label.

---

## Contents

1. [Quick start (5 minutes)](#1-quick-start-5-minutes)
2. [Three ways to check a product](#2-three-ways-to-check-a-product)
3. [Reading the results](#3-reading-the-results)
4. [Profiles](#4-profiles)
5. [All options](#5-all-options)
6. [Tips for photos](#6-tips-for-photos)
7. [Troubleshooting](#7-troubleshooting)
8. [Adding ingredients or profiles](#8-adding-ingredients-or-profiles)
9. [Running the evaluations](#9-running-the-evaluations)
10. [How it works](#10-how-it-works)
11. [Limitations](#11-limitations)

---

## 1. Quick start (5 minutes)

You need **Python 3.10 or newer**. Check with `python3 --version`.

```bash
# 1. Go into this folder
cd nollm_backup

# 2. Create a virtual environment and install the Python packages (one time)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 3. Install Tesseract, the free text reader used for photos (one time)
brew install tesseract          # macOS
# Windows: install from https://github.com/UB-Mannheim/tesseract/wiki
# Linux:   sudo apt install tesseract-ocr

# 4. Try it
.venv/bin/python cli.py --text "Water, Prunus Amygdalus Dulcis Oil, Parfum" --category skin
```

On Windows, use `.venv\Scripts\python` instead of `.venv/bin/python` in every command below.

**Interactive mode is the easiest way to start.** Run it with no options and it asks what to scan:

```bash
.venv/bin/python cli.py
```
```
Scan by: [1] barcode  [2] label photo (free OCR)  [3] paste ingredients  [4] label photo (Claude)
```

---

## 2. Three ways to check a product

### a) Paste the ingredient list (always works, offline)

```bash
.venv/bin/python cli.py --text "Whole grain oats, sugar, almonds, honey. May contain peanuts." --category food
```

Wrap the list in double quotes. Use `--category food` for things you eat; it turns off the skin rules, such as fragrance warnings for eczema. Use `--category skin` for anything that touches skin, including detergent.

### b) Barcode (needs internet)

```bash
.venv/bin/python cli.py --barcode 3017620422003
```

This looks the product up in **Open Food Facts**, then **Open Beauty Facts**. Both are free and need no account. Coverage is good for food, thinner for cosmetics, and poor for household products. If a product isn't found, use a photo or paste the list instead.

### c) Photo of the label

```bash
.venv/bin/python cli.py --photo ~/Desktop/lotion.jpg --category skin
```

This reads the photo **on your computer** with Tesseract. It's free and works offline. See [Tips for photos](#6-tips-for-photos). It works best on a close-up of the ingredient panel.

**Optional: AI photo reading.** `--photo-ai` sends the photo to Claude instead. It handles small or curved print much better, but costs about 1–2¢ per photo and needs an API key from [console.anthropic.com](https://console.anthropic.com). A claude.ai subscription doesn't include API access.

```bash
export ANTHROPIC_API_KEY=sk-ant-...      # don't commit or share this key
.venv/bin/python cli.py --photo-ai ~/Desktop/lotion.jpg
```

---

## 3. Reading the results

Example, for a body lotion checked against the primary-user profile:

```bash
.venv/bin/python cli.py --text "Water, Prunus Amygdalus Dulcis (Sweet Almond) Oil, Glycerin, Parfum, Linalool" --category skin
```
```
Pasted ingredients  [text, skin]
Profile: Tree-nut allergy + eczema (primary user)

Contains ingredients that conflict with your profile.

  ✖ CONFIRMED  Contains sweet almond oil (listed as "Prunus Amygdalus Dulcis (Sweet Almond) Oil"),
               a tree-nut ingredient. Flagged because of your tree-nut allergy.
  ▲ CAUTION    Contains fragrance (listed as "Parfum"), an added fragrance, a common eczema trigger.
               Flagged because of your eczema.
  ▲ CAUTION    Contains linalool (floral scent), a recognized fragrance allergen. Flagged because of your eczema.
  ? UNCERTAIN  Contains fragrance (listed as "Parfum"), a grouped ingredient whose individual components
               are not disclosed; it could include nut-derived components. Flagged because of your tree-nut allergy.
```

| Label | Meaning | Examples |
|---|---|---|
| **✖ CONFIRMED** | A listed ingredient conflicts with an allergy | almonds; sweet almond oil (*Prunus Amygdalus Dulcis*); walnut oil (*Juglans Regia*) |
| **▲ CAUTION** | A listed ingredient is a known skin trigger for this profile | fragrance/parfum, linalool, sodium lauryl sulfate, methylisothiazolinone |
| **? UNCERTAIN** | Couldn't be confirmed either way; worth checking | "may contain tree nuts"; "fragrance" or "natural flavors" (contents undisclosed); ingredients not in our reference |

Other things you may see:
- **"(listed as …)"** shows the exact wording on the label, next to the plain-language name.
- **"Matched by close spelling (91% similar); check the label"** means the name was misspelled or misread by OCR but is close to a flagged ingredient. Check it yourself.
- **"Not in our reference, could not be checked"** lists ingredients the tool doesn't know. They are not assumed to be fine.
- **A "!" line** is a warning, for example that the database entry looks incomplete or the photo was hard to read.
- **"No listed ingredients matched your profile"** is the best possible result. It is still not a guarantee.

**Same product, different person:** `--all-profiles` shows the product under every profile. The same lotion gets **no** nut flag for the eczema-only profile, and **no** fragrance flag for the nut-only profile.

**See everything it read:** `-v` (verbose) adds a table translating every ingredient (label name → plain name, how it matched, its tags) and the source link for each flag. Use it whenever a result looks wrong.

---

## 4. Profiles

```bash
.venv/bin/python cli.py --list-profiles
```

| Profile id | Who | Flags |
|---|---|---|
| `nut_eczema` *(default)* | Tree-nut allergy + eczema (our primary user) | everything below |
| `nut_only` | Tree-nut allergy only | tree nuts (confirmed), "may contain" nuts and undisclosed mixes (uncertain) |
| `eczema_only` | Eczema only | fragrance, fragrance allergens, irritants, allergy-causing preservatives, dyes (caution); **not applied to food** |
| `none` | No sensitivities | nothing flagged; useful to see the ingredient translation |

Choose one with `--profile nut_only`. To add your own, see [section 8](#8-adding-ingredients-or-profiles).

---

## 5. All options

| Option | What it does |
|---|---|
| `--text "…"` | Check a pasted ingredient list |
| `--barcode 123…` | Look up a barcode online |
| `--photo file.jpg` | Read a label photo with free local OCR |
| `--photo-ai file.jpg` | Read a label photo with Claude (paid, needs `ANTHROPIC_API_KEY`) |
| *(none of the above)* | Interactive mode: prompts you |
| `--category food\|skin\|unknown` | What kind of product it is. `food` skips skin rules. Default `unknown` applies all rules |
| `--profile ID` | Which profile to check against (default `nut_eczema`) |
| `--all-profiles` | Show results for every profile |
| `-v`, `--verbose` | Show the full ingredient translation and sources |
| `--list-profiles` | List profile ids |

Exit code is `0` on success and `1` on an error, such as a barcode not found or an unreadable photo.

---

## 6. Tips for photos

Ingredient print is usually the smallest text on a package. The free OCR needs letters at least **about 12 pixels tall** in the photo.

**Do:**
- Fill the frame with **just the ingredient panel**. Get close with the phone.
- Use even light. Tilt the product to avoid glare on shiny bottles.
- Hold steady. Blur hurts more than a small tilt does.
- Flatten curved labels as much as you can, or photograph one section at a time.

**Avoid:**
- Photos of the whole package from arm's length, where the ingredient line is tiny.
- Product mockups or images from websites, which are usually too low-resolution.

**The tool handles these automatically:** tilted, sideways, or upside-down photos; shadows and glare; light text on dark labels; phone noise; and large 12 MP photos, where it finds the text region on its own.

If OCR fails, it says why. Retake the photo closer, use `--photo-ai`, or paste the list.

---

## 7. Troubleshooting

| Message | What to do |
|---|---|
| `Tesseract is not installed` | `brew install tesseract` (Windows/Linux: see [Quick start](#1-quick-start-5-minutes)) |
| `OCR could not read an ingredient list … print is probably too small` | Retake the photo closer to the ingredient panel, use `--photo-ai`, or paste the text |
| `OCR confidence is low` (warning) | Results may have misreads; run with `-v` and compare to the label |
| `Barcode … not found` | The product isn't in the open databases. Use a photo or paste the list |
| `The ingredient list in openfoodfacts is very short and may be incomplete` | The database entry is partial. Check the physical label |
| `Photo scanning needs Claude API credentials` | Only for `--photo-ai`. Set `ANTHROPIC_API_KEY`, or use the free `--photo` |
| `ModuleNotFoundError: No module named 'rapidfuzz'` (or similar) | You're not using the virtual environment: run commands with `.venv/bin/python`, from inside `nollm_backup/` |
| `zsh: no matches found` / text cut off | Put the ingredient list in **double quotes** |

---

## 8. Adding ingredients or profiles

Everything the tool knows is in two JSON files. **No code changes needed.**

**Add an ingredient**: add an entry to `kb.json` → `ingredients`:

```json
{"id": "jojoba", "name": "jojoba oil", "tags": [],
 "synonyms": ["jojoba oil", "simmondsia chinensis seed oil"]}
```

- `name` is the plain-language name shown to the user.
- `synonyms` lists every way it appears on labels, including INCI/Latin names. Matching ignores capitals and punctuation.
- `tags` is what gets flagged. Use `[]` for a known harmless ingredient; this stops it showing as "unrecognized". The existing tags are `tree_nut`, `fragrance`, `fragrance_allergen`, `preservative_allergen`, `irritant`, `dye`, and `undisclosed_mix`.
- `sources` and `evidence` are optional: keys from the `sources` list at the top of the file, plus `strong`, `moderate` or `weak`.

**Add a profile**: add an entry to `profiles.json`:

```json
"fragrance_only": {"name": "Fragrance sensitivity", "conditions": ["fragrance_sensitivity"]}
```

The available conditions are `tree_nut_allergy`, `eczema`, and `fragrance_sensitivity`. To add a new condition, such as a peanut allergy, add a rule to `RULES` in `pipeline.py` that maps tags to a severity, and tag the matching ingredients in `kb.json`.

After any change, run `.venv/bin/python eval.py` to make sure nothing broke.

---

## 9. Running the evaluations

```bash
.venv/bin/python eval.py -v        # rules + matching: 20 products x 4 profiles
.venv/bin/python ocr_eval.py -v    # photo reading: 42 generated photos (~30 s)
```

- **`eval.py`** checks hand-written labels from all four categories against expected flags. It reports recall per category, false alarms, tree-nut recall (target ≥ 99%), and speed. Current result: 48/48 expected flags, 0 false alarms. Add test products in `eval_products.json`.
- **`ocr_eval.py`** generates label photos with problems like tilt, shadow, glare, noise, small text, sideways shots and 12 MP phone photos. It compares basic OCR with the preprocessed version. Current result: ingredients read went from 58% to 89%, correct flags from 26/42 to 39/42, about 0.3 s per photo. Use `--save DIR` to look at the test images.

**Caveat:** the eval labels and the knowledge base were written by the same people, and the OCR photos are generated. Real-world accuracy should be measured on real labels and photos.

---

## 10. How it works

```
barcode ── Open Food Facts / Open Beauty Facts ─┐
photo ──── preprocessing + Tesseract OCR ───────┤
photo ──── Claude vision (--photo-ai, optional) ┼─→ parse ─→ match ─→ rules × profile ─→ explanation
paste ──────────────────────────────────────────┘
```

1. **Parse:** split the list on commas, keeping parenthesized names like "(Sweet Almond)". Separate out "may contain" and "made in a facility…" statements.
2. **Match** each ingredient to `kb.json`, in this order: exact name → known name inside a longer one → close spelling (RapidFuzz) → distinctive word ("Macadsrnia Ternilolia" → macadamia) → otherwise *unrecognized*. Close-spelling matches only count when they point to a flagged ingredient, so a misread is never quietly treated as harmless.
3. **Rules:** each profile condition maps ingredient tags to a severity, for example `tree_nut → confirmed` for a tree-nut allergy.
4. **Explain:** fill in a sentence template. No AI is involved, so the same input always gives the same output.

**Photo preprocessing** (`ocr.py`), built for small print:
1. Find the text region on large photos.
2. Fix rotation and tilt, and invert light-on-dark text.
3. Denoise according to the measured noise level.
4. Enlarge so letters are about 34 px tall, then sharpen.
5. Remove shadows and glare.
6. Read several versions, plus a zoomed crop of the "Ingredients" block, and keep the version with the most recognized ingredients.

| File | Contents |
|---|---|
| `cli.py` | Terminal interface |
| `pipeline.py` | Lookup, photo extraction, parse, match, rules, explanations. Plain functions, easy to reuse |
| `ocr.py` | Photo preprocessing + Tesseract |
| `kb.json` | Ingredient knowledge base: about 60 entries with synonyms, INCI names, tags and sources |
| `profiles.json` | Demo profiles |
| `eval.py`, `eval_products.json` | Rules/matching evaluation |
| `ocr_eval.py` | Photo-reading benchmark |

**Using it from Python** (for example, from a future web app):

```python
import pipeline as P
product = P.from_text("Water, Prunus Amygdalus Dulcis Oil, Parfum", category="skin")
result = P.assess(product, "nut_eczema")
print(result.summary)
for flag in result.flags:
    print(flag.severity, flag.explanation)
```

---

## 11. Limitations

- **The knowledge base is small** (tree nuts, fragrance, and about 20 irritant groups). Ingredients it doesn't know show as *unrecognized*. They're never treated as fine, but they aren't explained either.
- **Free OCR needs close-up photos.** Letters about 6 px tall are unreadable by any OCR; use `--photo-ai` or paste the list.
- **Open database entries can be incomplete or wrong.** The tool warns when it detects this, but can't always tell.
- **The only conditions are** tree-nut allergy, eczema, and fragrance sensitivity.
- **It isn't medical advice.** Reactions vary from person to person. Flags are potential concerns, not diagnoses.

**Planned upgrades:**
1. LangGraph orchestration
2. An LLM step to resolve unclear matches
3. LLM-written explanations
4. A verifier agent
5. USDA data and caching

Each one plugs into the functions in `pipeline.py`.
