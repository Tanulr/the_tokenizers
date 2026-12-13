# IngrediWise front end

The full phone app for Maya, built on top of the existing engine. It follows the user journey: pick allergies, scan, see the result, ask about it, scan more, clear.

## Run it (one command)

```bash
.venv\Scripts\python.exe Frontend/server.py
```

Then open **http://localhost:8000**. For Windows setup, dataset images and model-provider commands, follow [RUNNING.md](../RUNNING.md).

- Install `ingrediwise/requirements.txt` into the project `.venv` first; tested with Python 3.14 on Windows.
- The real backend runs by default. `MODE=backup` uses local rules and OCR; `MODE=agents` uses the configured model provider. Restart after changing settings.
- `IW_FRONTEND_DEMO=1` explicitly enables the old demo matcher and its "Demo data" banner.
- Default host is `127.0.0.1`. Set `HOST=0.0.0.0` explicitly for a phone on the same Wi-Fi.

Cloud mode shows a notice before scanning that labels and selected allergies are sent to the configured provider. Use synthetic profiles for experiments.

### With the real engine and OpenAI photo reading

From the repo root, after the setup in `ingrediwise/README.md`:

```bash
export OPENAI_API_KEY=...        # optional; never commit it
export IW_TRUST_UNVERIFIED=1     # dev mode: the ingredient list isn't reviewed yet
ingrediwise/.venv/bin/python Frontend/server.py
```

Photos are read by OpenAI first. If that fails (no key, offline, timeout), Tesseract reads them, then Ollama. Our rules
decide every match. Only the label photo is sent to OpenAI, never the allergies. To keep photos on your computer, set
`IW_PHOTO_READERS=tesseract,ollama`. Anyone on the same Wi-Fi can open the app, and their photos use your OpenAI credit.

## Files

| File | What it is |
|---|---|
| `Frontend/index.html` | The whole app: plain HTML, CSS and JavaScript, system fonts, no build step |
| `Frontend/server.py` | Serves the page and two API routes: `POST /api/scan` and `POST /api/ask` |
| `Frontend/engine_adapter.py` | Maps browser picks and photos to the actual engine, then maps its results back to the UI. |

## Screens

| Screen | What Maya does | Rules it follows |
|---|---|---|
| **1. What should we check?** | Picks tree nuts and/or fragrance. "More options" has peanut, shea, coconut and argan as separate choices. "Something else?" lets her type her own (up to 5). Typing "nuts" asks which kind she means; typing something already listed ticks it instead. Then "Use these allergies for this session" or "Skip". | R1, R3, R9, R10, R12 |
| **2. Scan** | Sees "Checking for: …" with Edit. Picks Food or Skin care. Adds the product by pasting the list, typing a barcode or taking a photo. Optional product name. | R1, R4 |
| **3. Result** | AI notice at the top. **Matches first** (Contains, then Uncertain). Tap one for "What is this?" with its source. "No listed … found" for picks with no match. Printed warnings word for word. **Unknown ingredients folded into one line.** | R5, R6, R7, R8, R11 |
| **Ask** | Types a question about the product. "Is this safe?" always gets the fixed reply. Breathing trouble opens the emergency screen. Every answer says where it came from. | R6, R7, R8 |
| **Scanned this visit** | A list of this visit's scans. Tap one to reopen it. | R7 |
| **Emergency** | "Having a reaction?" at the top opens a full-screen "Call 911 now." with a call button. | R8 |
| **Clear everything** | Wipes allergies, scans and answers. Nothing is ever saved. | R2 |

**Demo helpers:** "Try an example" buttons fill in three made-up products (almond body lotion, fragrance-free face cream, granola bar). They're handy for the live demo.

## Backend connection

`run_engine()` now calls `Frontend.engine_adapter.scan()`. It supports text, barcode and photo input and maps `skincare` to the engine's `cosmetic` category. Photo scans read the label directly rather than substituting database ingredients. Warnings about unreviewed knowledge-base entries and OCR are displayed in the result.

`run_ask()` answers from existing ingredient matches. Safety and emergency questions are still intercepted first. Arbitrary custom allergies remain explicitly unsupported instead of being guessed. No browser profile is saved by the adapter.

`GET /api/config` reports runtime mode, provider, cloud status and browser timeout without exposing credentials. This server remains a development server, not a production deployment.

### `POST /api/scan`: request

```json
{
  "allergies": ["tree_nuts", "fragrance"],
  "custom_allergies": ["sesame"],
  "category": "skincare",
  "ingredients": "Water, Glycerin, PEG-60 Almond Glycerides, Parfum. May contain tree nuts.",
  "barcode": null,
  "photo": null,
  "name": "Almond body lotion"
}
```

- `allergies`: any of `tree_nuts`, `fragrance`, `peanut`, `shea`, `coconut`, `argan`. Can be empty.
- `custom_allergies`: words the user typed, e.g. `["sesame"]`. Already trimmed, at most 5, 40 characters each. Can be empty.
- `category`: `food` or `skincare`
- Exactly one of `ingredients`, `barcode` or `photo` is filled. `photo` is a `data:image/jpeg;base64,...` string, already shrunk to about 1600 px.
- `name`: optional, typed by the user

### `POST /api/scan`: response

```json
{
  "product": { "name": "Body lotion" },
  "matches": [
    {
      "status": "contains",
      "ingredient": "PEG-60 Almond Glycerides",
      "allergy": "tree_nuts",
      "source_name": "almond",
      "explanation": "Made from almonds. Almond is a tree nut.",
      "explanation_is_ai": false,
      "sources": [{ "label": "Team ingredient list", "url": null }]
    },
    {
      "status": "uncertain",
      "ingredient": "Parfum",
      "allergy": "fragrance",
      "note": "Its parts aren’t listed."
    }
  ],
  "no_match": [],
  "unsupported": [],
  "warnings": ["May contain tree nuts."],
  "unknown": ["Cocamide MEA"]
}
```

| Field | Required | Meaning |
|---|---|---|
| `matches` | yes | One entry per match. `status` is `contains` or `uncertain`. `ingredient` is the text exactly as on the label. `allergy` is which pick it matched. |
| `matches[].source_name` | no | What it comes from, e.g. `almond` |
| `matches[].note` | no | One short line, e.g. "The label does not identify which nuts may be present." |
| `matches[].explanation` | no | Plain-words explanation, shown under "What is this?". Set `explanation_is_ai: true` if a model wrote it, and the page adds the AI label. |
| `matches[].sources` | no | `[{label, url}]`, shown under the explanation |
| `no_match` | yes | Picks with no match. Shown as "No listed … ingredients found." |
| typed allergies | | In `matches[].allergy`, `no_match` and `unsupported`, use the exact typed word (e.g. `"sesame"`). |
| `unsupported` | no | Picks the engine can't check yet. Shown as "We can’t check this label for …". Until R10 is done, put `peanut`, `shea`, `coconut` and `argan` here. **Any typed allergy that isn't in the team-reviewed list must go here too** (R3: never stay quiet about it). |
| `warnings` | yes | Printed "Contains" / "May contain" lines, word for word |
| `unknown` | yes | Ingredients the engine couldn't identify |
| `product.name` | no | Used when the user didn't type a name (e.g. from a barcode lookup) |

**When the product or label can't be verified** (barcode not found, blurry photo, wrong version), return:

```json
{ "error": "cant_verify", "message": "I can’t verify the complete label for this exact product. Check your package or ask the manufacturer." }
```

### `POST /api/ask`: request and response

```json
{ "question": "What is parfum?", "allergies": ["fragrance"], "custom_allergies": [], "category": "skincare", "result": { "...": "the scan response" } }
```

```json
{ "answer": "“Parfum” means fragrance. The label doesn’t list which fragrance ingredients are inside.", "kind": "list" }
```

`kind` sets the label under the answer: `ai` → "AI-generated ingredient explanation. For information only.", `list` → "From our ingredient list.", `label` → "From the package label.", `fixed` → "Fixed reply."

## Built-in protections

- Never shows "safe", a green check or a score
- AI notice on every result, including reopened ones
- Printed warnings shown word for word
- "Is this safe?" always gets the fixed reply, in the page and on the server
- Breathing trouble always shows "Call 911 now."
- If the engine crashes or exceeds the browser timeout (60 seconds locally, 5 minutes in agent mode), the page shows a short message instead of breaking
- Allergy picks live only in the open page. Nothing is saved, and the server never logs request bodies.
