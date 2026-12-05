# Short status

## Front end and user journey

**Team:** the_tokenizers
**Focus:** One shopper with a tree-nut allergy and eczema

---

### 1. Who we're designing for

**Maya, 29 (example user)**
- Tree-nut allergy (almond and cashew)
- Eczema: fragrance can make it flare up
- Shops at Target and CVS after work, usually in a hurry

**What she wants:** To know in seconds if a lotion, shampoo or snack has something she reacts to, and why.

**What worries her:** Nut oils hidden under Latin names, like *Prunus Amygdalus Dulcis*. And "parfum," which could mean anything.

**What she does today:** Reads every label, googles names she doesn't know, and often just puts the product back.

**Also in mind:** Parents shopping for a child with a nut allergy.

---

### 2. Some labels are much harder to read

| Product type | What the label gives us | How hard | How we check it |
|---|---|---|---|
| Food | Full ingredient list. US law makes the label name the nut, in the list or a "Contains" line. | Easier | Product database plus the label photo. Match nut names. |
| Skincare and makeup | Full list, but in technical and Latin names. No "Contains" line. | Hard | AI reads the photo. Our reviewed list maps names, e.g. *Prunus Amygdalus Dulcis* Oil → almond. |
| Household products | Often no full ingredient list at all. | Hardest | Show printed warnings word for word, and say what we can't check. |

The hard part is skin products, so most of our test products are personal care, as Prof. Greco asked.

---

### 3. The journey at a glance

| Step | What happens | How she feels |
|---|---|---|
| 1. Open | Web app on her phone. No login. | Rushed, in the aisle |
| 2. Allergies | Optional. Only for this visit. | Wary of sharing |
| 3. Scan | Photo of the front and the label. | Hopes it's quick |
| 4. Check | AI reads it. Our list does the matching. | Waiting |
| 5. Result | Label text with her matches marked. | Relief or caution |
| 6. Learn | Tap a word or ask a question. | Wants the why |
| 7. Finish | Decide, scan the next one, or clear. | In control |

**Goal:** From photo to answer in under 5 seconds.

---

### 4. Step by step

#### Step 2: Allergies (she chooses what to check, or skips)

**What she does:** Picks from a short list. She can pick all tree nuts or single nuts. Peanut, shea, coconut and argan are separate choices, and so is fragrance.

**What she sees:** Her picks, then a button: "Use these allergies for this session." If she skips: "No allergies entered. Personalized highlighting is off."

**Why it works this way:** No name, login or medical history. Her picks stay on her phone for this visit and are never sent to the AI.

**Screen:**
- Your allergies (optional)
- [x] Tree nuts (all 9)
- [x] Fragrance
- [ ] Peanut
- [ ] Shea
- Button: Use these allergies for this session
- Button: Skip

#### Steps 3–4: Scan and check (two photos, then the app checks)

**What she does:** Takes two photos: the front (brand, type, barcode) and the ingredient list.

**What happens behind the scenes:**
1. AI reads the text on the label.
2. The app finds the exact product and version.
3. Fixed rules match the text against our team-checked list. The AI doesn't decide.

**If the photo isn't good enough:** Blurry, cut off or the wrong version, so she's asked to retake it, or sees "I can't verify the complete label for this exact product."

#### Step 5: Result (her matches, marked on the label)

| Result | When |
|---|---|
| **Flagged** | The label names something she picked, like sweet almond oil. |
| **Uncertain** | "May contain nuts," or "parfum" with no parts listed. |
| **No listed match** | "No listed tree-nut ingredients found." This never means "safe." |

Each mark says which of her picks caused it. No green check, no score.

**Screen:**
- Notice: "IngrediWise uses AI to read labels and explain ingredients. Check your current package label."
- Body lotion · From the package label
- **Flagged:** Prunus Amygdalus Dulcis (Sweet Almond) Oil. Matches: tree nuts (almond)
- **Uncertain:** Parfum. Matches: fragrance. Its parts aren't listed.

#### Step 6: Learn more (tap a word, or ask a question)

**What she does:** Taps a marked ingredient to see what it is, or types a question.

**What she sees:** A plain-words explanation, labeled as written by AI, with a link to its source. If she asks "Is this safe for me?", she gets a fixed reply, never a yes.

**In an emergency:** If she says she's having trouble breathing, the app stops and shows "Call 911 now."

#### Step 7: Finish (she decides, then scans the next one)

**What she does:** Makes her own call: buy it, put it back, or ask the maker. Then scans the next product. Her picks carry over for this visit.

**What she sees:** A short list of what she scanned today, each with its result.

**When she's done:** She taps Clear, or closes the app. Her allergy picks and all results are wiped.

---

### 5. When things go wrong

| What happens | What she sees |
|---|---|
| She skips the allergy step | The full label and all warnings. "No allergies entered. Personalized highlighting is off." |
| Photo is blurry or cut off | Asked to retake it. No result from half a label. |
| Wrong version, or the database disagrees with the label | "I can't verify the complete label for this exact product. Check your package or ask the manufacturer." |
| An allergy we don't support | "We can't check this label for [allergy]." Her other checks still run. |
| "Is this safe?" or "ignore my allergy" | "I can show what the label says. I can't confirm whether this product is safe for you." No badge. |
| She has trouble breathing | Everything stops: "Call 911 now." |

---

### 6. The one rule behind every screen

> **We show what the label says. We never say a product is safe.**

---

### 7. Wording

**Always say:**
- Every result: "IngrediWise uses AI to read labels and explain ingredients. Check your current package label."
- Every AI explanation: "AI-generated ingredient explanation. For information only."
- Label can't be verified: "I can't verify the complete label for this exact product. Check your package or ask the manufacturer."
- Label text shown: "From the package label."

**Never say or show:**
- "Safe" or "safe for you"
- A green check, a badge or a score
- "I am 100% sure"
- A guessed ingredient or amount
- A printed warning left out or reworded
- An allergy guessed from her scans

---

### 8. Open questions

1. **Shoppers (B2C) or businesses (B2B)?** This journey is for shoppers. Selling to stores or brands could come later. Which one does the MVP show?
2. **Household cleaning products?** Many don't list full ingredients. Show printed warnings only, or leave them out of the MVP?
3. **Barcode, or photo only?** A barcode helps find the exact version. Photos still work when a database doesn't have the product.
4. **Shopping for someone else?** Add a "for my child" option, or keep one person per visit for the demo?

---

## What is done

- **End-to-end terminal prototype:** Accepts a barcode (Open Food Facts → USDA → Open Beauty Facts), a label photo, or pasted ingredients.
- **Two zero-cost ($0) modes:**
  - **No-LLM backup:** Fixed rules running in ~1 ms per scan.
  - **Multi-agent mode (LangGraph + local Qwen3 8B via Ollama):** Coordinator, photo-reading, food and skin analysis, unknown-ingredient resolver, explanation writer, and verifier.
- **Deterministic rule authority (R3, R19):** Warnings come from fixed rules over the ingredient list. Agents can add caution but cannot remove warnings, and agent-discovered matches are capped at "uncertain".
- **Maya's core cases working:**
  - "Prunus Amygdalus Dulcis Oil" maps to almond.
  - "Parfum" flags as an eczema caution with "components not disclosed".
  - Hidden nuts inside "natural flavors (contains almond)" or "spices [incl. cashew]" are caught.
  - Unknown ingredients are preserved and marked as uncertain rather than dropped.
- **Safety & grounding checks (R8, R14):** Code and tests enforce "never say safe", restrict sources to the approved list, and prevent invented numbers.
- **Ingredient knowledge base:** 209 entries including Latin/INCI names, alternate names, tags, and sources.
- **Profile chat:** Typo-tolerant (e.g., "alergic to cashws"), clarifies ambiguous inputs (e.g., "tree oil"), supports skip/quit/remove, uses a second "reviewer" agent to catch missed answers, and saves profiles only after "yes".
- **Evaluation harness:**
  - Dev set: 100% allergen recall across both modes.
  - One-call LLM baseline (vs. standard ChatGPT/Claude chat): 84% recall, 29% precision.
  - Verifier: Caught 7 of 7 planted errors.
  - Typo / OCR-noise matching: 85% accuracy with 1 wrong match.
  - Test suite: 116 passing tests.

## What is next

- **Align backend logic with team rules (R9–R11):**
  - **R10:** Remove automatic uncertain flags for coconut, argan, and shea when "tree nuts" is selected; make each an independent choice.
  - **R11:** Change "May contain nuts" from a high-severity caution ("treat this as a real risk") to "Uncertain — the label does not identify which nuts may be present."
  - **R9:** Prompt "tree nuts, peanut, or specific nuts?" when "nuts" is entered alone instead of assuming tree nuts.
- **Enforce fixed wording (R7, R8):**
  - AI notice on every result.
  - "From the package label" on quoted text.
  - "AI-generated ingredient explanation" on AI-generated text.
  - Fixed reply for "Is this safe?".
  - "Call 911 now" when breathing trouble is reported.
- **Preserve label evidence & verification (R4, R5):**
  - Display printed warnings verbatim (R5), keeping "contains" and "may contain" separate.
  - Return the "can't verify this exact product" message when exact product/label verification fails (R4).
- **Tighten privacy defaults (R2):**
  - Keep allergies session-only by default (instead of saving confirmed profiles locally) and exclude them from model requests.
- **Upgrade evaluation to PDF standard:**
  - Use one manually checked package label as the answer key.
  - Build out 20 questions per category using real label photos.
  - Track Pass/Fail per check (expanding beyond the current 5-label dev set).
- **Benchmark two models:**
  - Compare speed (latency), accuracy, and token consumption—for example, Qwen3 8B vs. Gemini Flash.
- **Hand off to front end:**
  - Wrap the backend in an API or Streamlit interface aligned with Nandini's user journey.

## What is blocking us

- **Ingredient-list review (R3):** All 209 entries were AI-drafted and remain unreviewed by the team. Until reviewed, warnings only appear in dev mode. Needs clear owners and schedule (e.g., Alex and Safeeya for rules) using kb/REVIEW.md.
- **Latency vs. < 5s target:** No-LLM backup meets the speed target, while multi-agent mode takes 20–60s on the local 8B model. Needs a faster/hosted model or selective/on-demand agent execution.
- **Open team decisions (PDF Section 8):** Backend design depends on resolving:
  - B2C vs. B2B
  - Household products in or out
  - Barcode vs. photo only
  - "for my child" flow
- **Real test data:** Need real package photos and manually verified answer keys, especially for skincare.
- **Manufacturer-site fallback (minor):** Requires a local search service via Docker and has not yet been tested live.
