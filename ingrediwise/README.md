# IngrediWise (multi-agent backend, free stack)

IngrediWise checks packaged food, skincare, makeup and personal-care products against one person's allergy and skin-sensitivity profile. You can give it a barcode, a label photo or pasted ingredients.

It has two modes, and both run in the terminal and cost $0:

| Mode | What runs | Needs |
|---|---|---|
| `MODE=backup` (default) | Deterministic pipeline: lookup or Tesseract OCR, then parse, normalize, rules and template text | Nothing beyond `pip install` (+ `brew install tesseract zbar` for photos) |
| `MODE=agents` | LangGraph multi-agent graph on top of the same tools | A local LLM via Ollama, or a free Gemini key |

> **Never says "safe".** IngrediWise reports what it found ("no listed tree nut ingredients found"). Unknown ingredients are always shown as *uncertain*. It does not diagnose anything or predict reactions. Always check the physical label.

## Try it in 5 minutes (for teammates)

```bash
git clone https://github.com/Tanulr/the_tokenizers.git && cd the_tokenizers
git checkout jg5150
python3 -m venv ingrediwise/.venv && ingrediwise/.venv/bin/pip install -r ingrediwise/requirements.txt
export IW_TRUST_UNVERIFIED=1                     # the KB is AI-drafted and not yet reviewed (section 6)

# 1. Check pasted ingredients against every demo profile
ingrediwise/.venv/bin/python -m ingrediwise.cli --text "Water, Glycerin, Prunus Amygdalus Dulcis Oil, Parfum" --all-profiles
# 2. Look up a real product by barcode (needs internet)
ingrediwise/.venv/bin/python -m ingrediwise.cli --barcode 3017620422003 --profile nut_only
# 3. Menu-driven mode
ingrediwise/.venv/bin/python -m ingrediwise.cli
# 4. Run the tests
ingrediwise/.venv/bin/python -m pytest ingrediwise/tests -q
```

Requires Python 3.11+. Photos need `brew install tesseract zbar` (Linux: `apt install tesseract-ocr libzbar0`). To make your own profile by chatting, and to use the LLM agents, set up Ollama (section 2), then run `--onboard` and scan with `--profile <the name you chose>`. Everything runs on your machine and costs nothing.

---

## 1. Quick start (backup mode, no LLM)

```bash
cd ingrediwise
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
brew install tesseract zbar            # only for photos (OCR, barcode-in-photo)
cd ..                                  # commands run from the repo root

export IW_TRUST_UNVERIFIED=1           # see section 6: the KB is not reviewed yet
ingrediwise/.venv/bin/python -m ingrediwise.cli --text "Water, Glycerin, Prunus Amygdalus Dulcis Oil, Parfum" --all-profiles
ingrediwise/.venv/bin/python -m ingrediwise.cli --barcode 3017620422003 --profile nut_only
ingrediwise/.venv/bin/python -m ingrediwise.cli --photo label.jpg -v
ingrediwise/.venv/bin/python -m ingrediwise.cli          # interactive menu
```

Useful options:
- `--profile NAME` / `--all-profiles` / `--list-profiles`
- `--category food|cosmetic`
- `--name "Lip balm"`: the product name helps decide exposure (leave-on, rinse-off, eyes, lips)
- `-v`: shows each ingredient's mapping and the per-step log with tokens and latency

## 2. Agent mode (local and free with Ollama)

```bash
brew install ollama && brew services start ollama
ollama pull qwen3:8b                  # text agents (~5 GB)
ollama pull qwen3-vl:8b-instruct      # photo extraction (~6 GB)

MODE=agents IW_TRUST_UNVERIFIED=1 ingrediwise/.venv/bin/python -m ingrediwise.cli --text "..." -v
ingrediwise/.venv/bin/python -m ingrediwise.cli --onboard   # chat with the profile agent, then save the profile
```

**Gemini instead of Ollama:** get a free key at Google AI Studio (no billing), then run `export GOOGLE_API_KEY=...` and `LLM_PROVIDER=gemini`. Model IDs live in `config.py` (`GEMINI_TEXT_MODEL`, `GEMINI_VISION_MODEL`); check AI Studio for the current Flash / Flash-Lite names.

**Privacy:** Gemini's free tier may use your inputs to improve Google's products, so send only synthetic profiles and product labels through it. `LLM_PROVIDER=ollama` keeps everything on your machine. Onboarding chat text is never stored; only the confirmed, structured profile is saved (in `ingrediwise/.data/`, which is gitignored).

## 3. Settings (environment variables, see `config.py`)

| Variable | Default | Meaning |
|---|---|---|
| `MODE` | `backup` | `backup` or `agents` |
| `LLM_PROVIDER` | `ollama` | `ollama` or `gemini` |
| `OLLAMA_TEXT_MODEL` / `OLLAMA_VISION_MODEL` | `qwen3:8b` / `qwen3-vl:8b-instruct` | |
| `IW_TRUST_UNVERIFIED` | off | Development switch: lets unreviewed KB entries drive rules (section 6) |
| `FUZZY_THRESHOLD` | `92` | RapidFuzz `token_sort_ratio` cutoff |
| `USDA_API_KEY` | `DEMO_KEY` | Free key from api.data.gov (DEMO_KEY is heavily rate-limited) |
| `IW_WEB_LOOKUP` / `SEARXNG_URL` | off / empty | Optional manufacturer-site lookup (section 7) |
| `LOOKUP_TIMEOUT_S` | `2` | Per-source timeout |

## 4. Architecture

```
barcode ─► cache ─► Open Food Facts ─► USDA FDC ─► Open Beauty Facts ─► [web: manufacturer site] ─► ask for photo
photo   ─► pyzbar barcode? ─► lookup     else ─► vision LLM (agents) / Tesseract OCR (backup, and the agents fallback)
text    ─────────────────────────────────────────────────────────────────────────┐
                                                                                  ▼
parse (commas outside parentheses, % and *, traces) ─► normalize: exact ─► whole-phrase ─► fuzzy ─► [LLM pick] ─► [resolver agent]
      ─► match_profile (THE ONLY flag source) + match_looking_for
      ─► [food | skin agent: exposure + suspected hidden sources]
      ─► explanation (template | explanation agent) ─► verifier (checks + agent) ─► [one rewrite] ─► finalize (invariants in code)
```

| Path | What it does |
|---|---|
| `config.py` | Settings |
| `llm.py` | **The only file that imports a provider SDK** (`get_text_llm()`, `get_vision_llm()`) |
| `schemas.py` | All Pydantic models (Profile, ExtractedLabel, ResolvedIngredient, Flag, AnalysisReport, Explanation, VerificationReport, ScanResult…) |
| `kb/seed_ingredients.json` | 209 entries: tree nuts (food and INCI/Latin), fragrance, the EU fragrance allergens, essential oils, preservatives, irritants, dyes, sesame, milk, carmine, coconut-derived surfactants, "looking for" actives, and neutral look-alikes (nutmeg, witch hazel, jojoba) |
| `kb/load_kb.py` | Builds the SQLite tables and regenerates `kb/REVIEW.md` |
| `tools/` | `lookup`, `barcode`, `parse`, `normalize`, `rules`, `kb_tools`, `checks`, `explain` (templates), `extract` + `ocr` (Tesseract), `web` |
| `agents/` | `prompts.py` (the spec prompts, verbatim) plus the profile, coordinator, extraction, resolver, food/skin, explanation and verifier agents |
| `graph.py` | LangGraph wiring for `MODE=agents` |
| `backup_pipeline.py` | The no-agent pipeline; its `analyze()` is also the deterministic core the graph reuses |
| `cli.py` | Terminal interface (a Streamlit app is not built yet) |
| `eval/` | `data/` (dev/test jsonl, profiles, synthetic, photos), `make_synthetic.py`, `run_eval.py` |
| `tests/` | pytest: parser, normalize, rules, safety invariants, web guardrails |

**Routing:** when the route is obvious from state (barcode → lookup, photo → extraction, known category), it is decided in code and logged as `deterministic`. The coordinator LLM runs only for the ambiguous case: an unknown category (pasted text or a photo) where the food-vs-cosmetic heuristic is unsure.

## 5. Safety invariants (enforced in code and covered by `tests/test_safety.py`)

1. Flags come only from `match_profile` (origin `rules`) or the verifier (origin `verifier`). Verifier flags are forced to *uncertain*, their ID must exist in the KB, and their term must appear in the label text. Anything else is dropped (`checks.enforce_flags`).
2. No step removes or downgrades a flag. `finalize` asserts that the final flags contain every rules flag, at the same level or higher.
3. Unknown ingredients are never dropped: they are listed and flagged *uncertain* for anyone with allergies, or with sensitivities on a skin product.
4. Output text never contains "safe", diagnoses, reaction predictions or absence guarantees. It must also explain every flag, keep the headline firm when an allergen is confirmed, cite only KB sources and use only numbers from the data. A violation gets one rewrite, then the template fallback.
5. Highlights ("on your list") are rendered after the warnings and never change them.
6. Only `verified: true` KB entries drive rules (see section 6).
7. Each agent is limited to 4 tool calls, the graph has a recursion limit, and there is at most one rewrite. **An LLM never decides a firm flag:** ingredients mapped by the LLM pick or the resolver can produce at most an *uncertain* flag.
8. A profile is saved only after the user confirms it. Onboarding messages are not stored.

## 6. The knowledge base needs a human review

The AI assistant drafted all 209 KB entries, so they are all `verified: false`. Under invariant 6, **no specific warnings appear until your team reviews them.** Until then, ingredients that match unreviewed entries show as *uncertain*.

- **For development and demos:** set `IW_TRUST_UNVERIFIED=1`. Every result then shows a "KB NOT YET REVIEWED" banner.
- **To review an entry:** open `kb/REVIEW.md`, check its synonyms, tags and source, fix anything wrong in `kb/seed_ingredients.json`, and set `"verified": true`. Then run `python -m ingrediwise.kb.load_kb` to rebuild the database and the checklist.
- **Pay extra attention to:**
  - entries tagged `contested`: argan, shea, coconut, kukui and the coconut-derived surfactants, which only ever produce *uncertain* flags;
  - the fuzzy look-alikes.

## 7. Optional: manufacturer-site web lookup

This step is off by default. It runs only after every database misses:

1. UPCitemdb's free trial API gets the product name and brand.
2. SearXNG searches for "*brand product* ingredients".
3. Only the brand's own domain and SmartLabel pages are used. Retailers (Amazon, Walmart, Target, Sephora…) are never fetched.
4. robots.txt is checked, and pages are fetched one at a time with timeouts.
5. The ingredient list is extracted. Every item must appear **word for word** on the page, or it is dropped.
6. If the brand or name doesn't clearly match, you get an *"Is this your product?"* prompt.
7. Results are labelled *"found on [site], may differ from your package"* and cached with the URL and date. Web data can add warnings but never confirms that an allergen is absent.

```bash
# needs a SearXNG instance with JSON output enabled (e.g. docker run -p 8888:8080 searxng/searxng)
SEARXNG_URL=http://localhost:8888 ingrediwise/.venv/bin/python -m ingrediwise.cli --barcode 0123456789012 --web
```

The guardrails are tested offline in `tests/test_web.py`. A live search hasn't been tested yet because this machine has no Docker or SearXNG.

## 8. Tests and evaluation

```bash
ingrediwise/.venv/bin/python -m pytest ingrediwise/tests -q            # 48 tests
export IW_TRUST_UNVERIFIED=1
ingrediwise/.venv/bin/python -m ingrediwise.eval.make_synthetic        # synthetic cases + rendered label photos
ingrediwise/.venv/bin/python -m ingrediwise.eval.run_eval --split dev --mode backup
ingrediwise/.venv/bin/python -m ingrediwise.eval.run_eval --split dev --mode backup --photos   # Tesseract on the photos
ingrediwise/.venv/bin/python -m ingrediwise.eval.run_eval --split dev --mode agents --baseline --ablation --profile-mapping
```

`run_eval.py` runs every case with every profile, with the category set to *unknown*, so routing is tested too. It prints per-category tables:
- allergen recall, flag recall and precision, and level accuracy
- normalization accuracy and routing accuracy
- hallucination-check failures and LLM calls/tokens
- p50/p95 latency
- the **first failing stage** for every miss

It also reports on the synthetic sets:
- OCR-noise normalization
- inserted allergens
- the verifier's catch rate on planted faulty explanations
- hidden sources, such as "natural flavors (contains almond)"
- unknown ingredients (the KB entry is removed, and the item must stay unknown rather than be misassigned)
- profile-agent mapping

`--baseline` adds a single LLM call that judges the label and profile directly. `--ablation` steps through exact → +fuzzy → +LLM pick → +resolver → +verifier. CSVs are written to `eval/results/` (gitignored).

`dev.jsonl` and `test.jsonl` contain 5 example records each so the format is clear; **the team should add more real products.** Scores on these records are optimistic because the same people wrote the KB and the gold labels.

### Results snapshot (dev split, `qwen3:8b` on a 16 GB Mac, `IW_TRUST_UNVERIFIED=1`, Dec 2026)

| What | Result |
|---|---|
| Backup mode, pasted text and Tesseract on the rendered photos (22 runs) | 100% allergen recall, 100% flag precision, 0 hallucination-check failures; ~1 ms per scan (text), ~0.3 s (photo) |
| Agent mode (22 runs) | Same flags as backup (the agents can't change flags); 0 hallucination-check failures; ~3 LLM calls per scan; p50 23 s, p95 59 s |
| **Baseline:** one LLM call judging label and profile | 84% allergen recall, **29% flag precision**, 77% level accuracy |
| OCR-noise spellings (80 synthetic) | 4% exact only → 85% with fuzzy matching; 1 misassigned (to another vitamin C form) |
| Verifier on planted faulty explanations | 7 of 7 caught, 0 false alarms |
| Hidden source ("natural flavors (contains almond)") | Found by the pipeline, and by the verifier when the flag is removed: 3 of 3 |
| Unknown ingredients (KB entry removed) | 6 of 6 stay unknown, none misassigned |
| Profile agent on 6 free-text descriptions | 4 of 6 mapped exactly. One stored "fragrance" too narrowly, and one missed "ceramides". It also guesses "MI" instead of asking. The user confirms the summary before anything is saved. |

The ablation steps (exact → +fuzzy → +LLM pick → +resolver) score the same on dev because the dev labels contain no unknown spellings. Add noisy or unknown labels to `test.jsonl` to separate them.

## 9. Where this differs from the spec, and why

- **"Contains:" statements count as ingredients, not traces.** The spec puts them in `traces`, but traces can only produce *uncertain* flags, and "Contains: almonds" is a declared allergen.
- **Agents can't touch flags.** The analysis agents run *after* the deterministic tools, and their output schema has only `exposure` and `suspected_hidden_sources`.
- **Code assembles each explanation line.** The explanation agent writes the headline and one "why it matters" sentence per flag; code adds the level word, label name and KB citation, because an 8B model got those wrong.
- **The verifier makes one structured call.** Its tools are run in code and passed in, because a tool-calling verifier on `qwen3:8b` looped until it hit the step limit.
- **Unknown ingredients are flagged for allergy profiles too.** The spec says sensitivities only; this is more cautious.
- **Some rules are scoped by product type.** Intolerances apply to food and lip products only. Skin-condition rules are not applied to food.
- **Normalization has extra steps.** There is a whole-phrase step between exact and fuzzy matching (it catches "almonds and cashews" and "natural flavors (contains almond)"). A strong whole-name fuzzy match beats a short phrase found inside a misspelled name. A top candidate that is clearly ahead of the runner-up is accepted from score 85.
- **Profile agent:** the `update_profile` tool accepts loose argument shapes and normalizes them in code (the 8B model sent dicts for lists and retried until it ran out of steps). Allergies must be KB *tags* (an ingredient ID is converted to its tags). `kb_search` also offers family tags such as `tree_nut:all`. Code always shows the summary for confirmation, even if the agent forgets to.
- **`create_react_agent` is deprecated in LangGraph 1.x.** It still works but will be removed in 2.0.
- **Latency:** a full agent scan takes roughly 20–60 s on `qwen3:8b` on a laptop. The 10 s target is realistic only with Gemini.

## 10. Limitations

- The KB is AI-drafted and unreviewed (section 6), and the eval sets are tiny and hand-written.
- Photo extraction by the vision LLM can't be grounded against the image. Tesseract can't read very small print (letters about 6 px high).
- Open Food Facts ingredient text is sometimes truncated. The database's allergen tags are added as a backstop, along with an "incomplete" warning.
- The tool covers one user's profile at a time. Household products, nutrition and RAG are out of scope.
