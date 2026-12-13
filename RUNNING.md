# Running IngrediWise on Windows

The frontend calls the real backend. Start with local rules, then use the same images with Gemini, Claude or Google Cloud Vertex AI. Use Python 3.12 or newer and a project-local virtual environment. Installing the repository does not call model APIs or download Ollama models.

## Open the repository

Use PowerShell:

```powershell
cd path\to\the_tokenizers
$env:PYTHONUTF8 = "1"
```

For a fresh clone, install dependencies once:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --cache-dir .\.cache\pip -e ".[dev]"
Copy-Item .env.example .env
```

Copy the example only on first setup; do not overwrite existing settings. The CLI and frontend load the repository's `.env`; existing shell variables take precedence. No environment activation or global execution-policy change is needed. Runtime data lives in `ingrediwise/.data/`; experiment output goes in `.runs/`. Both are ignored by Git. Installed commands are `.venv\Scripts\ingrediwise.exe` and `.venv\Scripts\ingrediwise-web.exe`.

## Run the frontend

```powershell
$env:MODE = "backup"
$env:IW_TRUST_UNVERIFIED = "1"
.\.venv\Scripts\python.exe .\Frontend\server.py
```

Open **http://localhost:8000**. Leave the terminal running; **Ctrl+C** stops the server. If the port is busy, set `$env:PORT = "8001"` first and open port 8001.

`IW_TRUST_UNVERIFIED=1` is for development: the ingredient knowledge base is AI-drafted and unreviewed. It activates those rules and displays a warning. It does not mark entries verified. Without that variable, unreviewed matches remain uncertain.

In the browser:

1. Select **Tree nuts** and **Fragrance**, then continue.
2. Choose **Skin care** and paste `Water, Prunus Amygdalus Dulcis Oil, Parfum`. Expect an almond match and a fragrance caution in development mode.
3. Switch to photo input and upload an ingredient image from `datasets/final_dataset/`. Choose **Food** for groceries and **Skin care** for body-care products. The optional product name helps the engine identify rinse-off versus leave-on products.

Photos are read directly; barcode input performs product-database lookup. The browser does not automatically read a dataset product's metadata. Follow-up answers use matches from the current scan rather than an unrestricted chatbot. Custom allergies outside the supported picks remain explicitly unsupported.

The default mode uses no model API. It uses Tesseract if available on PATH, or **built-in Windows OCR** where an installed recognition language and local PowerShell policy permit the helper. The code does not override that policy. Windows OCR returns no confidence scores: the pipeline uses a placeholder and displays a warning, not measured OCR confidence. Small, blurry, curved or multilingual labels can still be misread. On macOS, system OCR prerequisites can be installed with `brew install tesseract zbar`; on Debian/Ubuntu use `tesseract-ocr` and `libzbar0`.

The development server binds to `127.0.0.1`. To use a phone on your own Wi-Fi, explicitly set `$env:HOST = "0.0.0.0"` before starting and use the printed LAN address. This is not a production/cloud deployment.

## Test dataset photos from the terminal

Open a second PowerShell window and repeat the `cd` above:

```powershell
$env:PYTHONUTF8 = "1"
$env:IW_TRUST_UNVERIFIED = "1"
$photo = (Get-ChildItem '.\datasets\final_dataset\food\G003_*\*ingredients*' -File).FullName

.\.venv\Scripts\python.exe -m ingrediwise.cli --photo $photo --photo-only --category food --profile both --mode backup --json-out .runs\g003-backup.json -v
```

This selects Calbee reduced-sugar cereal. The verified local run found **almonds**, displayed unknown/OCR cautions, and used **0 LLM calls**. The first Windows OCR run took approximately 14 seconds. This is a smoke test, not an accuracy measurement.

For body wash:

```powershell
$skinPhoto = (Get-ChildItem '.\datasets\final_dataset\body_care\B004_*\*ingredients*' -File).FullName
.\.venv\Scripts\python.exe -m ingrediwise.cli --photo $skinPhoto --photo-only --category cosmetic --profile eczema_only --mode backup --json-out .runs\b004-backup.json -v
```

Product B004's ingredient image also passed a real frontend HTTP scan and produced a fragrance match.

| Option | Meaning |
| --- | --- |
| `--photo-only` | Read the image directly, skipping barcode/database substitution. Use this for model comparisons. |
| `--category food` / `cosmetic` | Groceries / body-care products. The browser calls `cosmetic` “Skin care.” |
| `--profile nut_only` | Tree-nut demo profile. |
| `--profile eczema_only` | Eczema/fragrance demo profile. |
| `--profile both` | Combined tree-nut and eczema/fragrance profile. |
| `--profile neither` | No personalized sensitivities. |
| `--name "Body wash"` | Optional product name; helps identify exposure. |
| `--text "Water, Parfum"` | Analyze pasted text instead of a photo. |
| `--barcode 3017620422003` | Use product-database lookup instead of a photo. |
| `--json-out PATH` | Save the result, extracted text, source, node logs, timing and token usage. |
| `-v` | Show normalization and execution logs. |

## Gemini API

Create a key in [Google AI Studio](https://aistudio.google.com/). Enter it locally, not in chat or a Git commit. These commands hide key entry:

```powershell
$secret = Read-Host 'Gemini API key' -AsSecureString
$env:GOOGLE_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
$env:GEMINI_TEXT_MODEL = "gemini-3.5-flash-lite"
$env:GEMINI_VISION_MODEL = "gemini-3.5-flash-lite"

.\.venv\Scripts\python.exe -m ingrediwise.cli --photo $photo --photo-only --category food --profile both --mode agents --provider gemini --json-out .runs\g003-gemini.json -v
```

Set `$photo` using the dataset command in the same terminal first. Override the model variables with another available image/tool-capable model if needed. The old `gemini-2.5-flash` default is deprecated; the new default follows Google's [model documentation](https://ai.google.dev/gemini-api/docs/models). Availability, quotas and billing depend on your account.

## OpenAI photo reader

Add `OPENAI_API_KEY` to the ignored repository-root `.env`. For OpenAI photo reading with local matching:

```dotenv
MODE=backup
IW_PHOTO_READERS=openai,tesseract
OPENAI_API_KEY=your_key_here
```

Start the frontend using `.\.venv\Scripts\python.exe Frontend/server.py`. OpenAI reads the label; the rules and explanation run locally. Pasted text makes no model call in this mode. The fallback reader runs only if OpenAI fails. The model defaults to `gpt-5.4-mini`, configurable with `OPENAI_VISION_MODEL`.

Full agent mode is separate: set `MODE=agents` and `LLM_PROVIDER=openai`. It can make many API calls and sends the selected profile as well as the label. CLI agent scans accept `--provider openai`. Restart after changing settings.

## Claude API

Create an Anthropic key in the [Claude Console](https://console.anthropic.com/):

```powershell
$secret = Read-Host 'Anthropic API key' -AsSecureString
$env:ANTHROPIC_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
$env:ANTHROPIC_TEXT_MODEL = "claude-haiku-4-5-20251001"
$env:ANTHROPIC_VISION_MODEL = "claude-haiku-4-5-20251001"

.\.venv\Scripts\python.exe -m ingrediwise.cli --photo $photo --photo-only --category food --profile both --mode agents --provider anthropic --json-out .runs\g003-claude.json -v
```

Both models can be overridden with supported model IDs from your account. The [ChatAnthropic adapter](https://docs.langchain.com/oss/python/integrations/chat/anthropic) supports image input, tools and structured output. The application does not assume that API calls are free.

## Google Cloud / Vertex AI

**Gemini is a model family; GCP is the cloud platform.** The `vertex` provider calls Gemini through your Google Cloud project using its credentials and billing. Hosting the frontend on Cloud Run is a separate task and is not configured here.

Use your own Google Cloud project with billing and the Vertex AI API enabled, and an account authorized to invoke the selected model. Install the Google Cloud CLI if needed. No cloud project, billing or service configuration was changed by this setup.

Authenticate using [Application Default Credentials](https://cloud.google.com/vertex-ai/generative-ai/docs/start/gcp-auth):

```powershell
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID

$env:GOOGLE_CLOUD_PROJECT = "YOUR_PROJECT_ID"
$env:GOOGLE_CLOUD_LOCATION = "global"
$env:VERTEX_TEXT_MODEL = "gemini-3.5-flash-lite"
$env:VERTEX_VISION_MODEL = "gemini-3.5-flash-lite"

.\.venv\Scripts\python.exe -m ingrediwise.cli --photo $photo --photo-only --category food --profile both --mode agents --provider vertex --json-out .runs\g003-vertex.json -v
```

Choose a supported model and location for your project. The [Google adapter](https://docs.langchain.com/oss/python/integrations/chat/google_generative_ai) receives explicit backend selection, project, location and credentials, so Developer API and Google Cloud tests remain separate.

## Use a cloud model in the frontend

Stop the existing server with Ctrl+C. In the **server's terminal**, set the appropriate key or Google Cloud credentials and model variables above, then:

```powershell
$env:IW_TRUST_UNVERIFIED = "1"
$env:MODE = "agents"
$env:LLM_PROVIDER = "gemini"  # or "anthropic" or "vertex"
.\.venv\Scripts\python.exe .\Frontend\server.py
```

Refresh the browser. Settings are read at startup; an already-running server does not inherit changes from another terminal. Cloud mode sends labels and selected allergy profiles to the chosen provider, and shows a notice before scanning. Use synthetic profiles for experiments. Multiple agent calls can occur per scan and provider billing applies. The browser allows up to five minutes for an agent scan; stopping a browser request does not guarantee provider-side cancellation.

Return to local rules with `$env:MODE = "backup"` and restart the server. The old frontend demo is available only if you explicitly set `$env:IW_FRONTEND_DEMO = "1"`; leave it unset to use the real backend.

## Optional: local Ollama models

Ollama is installed on this machine but currently has no models. These are large downloads, so none were downloaded automatically:

```powershell
ollama pull qwen3:8b
ollama pull qwen3-vl:8b-instruct
.\.venv\Scripts\python.exe -m ingrediwise.cli --photo $photo --photo-only --category food --profile both --mode agents --provider ollama --json-out .runs\g003-ollama.json -v
```

Open the Ollama app or run `ollama serve` if the service is stopped. The vision model reads images; the text model handles the other agent stages. Hardware determines memory use and latency.

## Compare experiments

Start with one image and the same profile for each provider. Inspect `.runs/g003-*.json`, especially `product.ingredients_text`, `product.source`, `report.flags`, `verification` and `log`. `photo-llm` indicates model extraction; `photo-ocr` indicates local OCR. Individual agent stages can fall back after errors: `mode: agents` alone does not prove every model call succeeded.

Summarize recorded token usage and node timings:

```powershell
Get-ChildItem .runs\g003-*.json | ForEach-Object {
    $run = Get-Content $_.FullName -Raw | ConvertFrom-Json
    [pscustomobject]@{
        File = $_.Name
        Source = $run.product.source
        Flags = $run.report.flags.Count
        InputTokens = ($run.log | Measure-Object input_tokens -Sum).Sum
        OutputTokens = ($run.log | Measure-Object output_tokens -Sum).Sum
        RecordedMilliseconds = ($run.log | Measure-Object latency_ms -Sum).Sum
    }
} | Format-Table -AutoSize
```

Recorded timings are pipeline node timings, not an API invoice or a separate wall-clock benchmark. Cloud cost is not estimated or hard-coded to $0. Compare extracted text against the original image, not just flag counts.

Provider switching tests the **same rules-based application with different models**. The agents still use the application's deterministic flags. The existing `ingrediwise.eval.run_eval --baseline` targets the small development fixtures. The separate golden-workbook benchmark below uses the supplied expected answers and preserves them unchanged; the original smoke tests do not establish accuracy.

## Benchmark the golden workbook

Provide your own path to the supplied golden workbook; it is not bundled with the package. It contains 90 checks across 60 products: 30 food/tree-nut checks, 30 body-care/tree-nut checks and 30 body-care/fragrance checks. Each row's image filename is matched inside its product folder. Expected answers and existing chat predictions are used only for scoring. See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for the measured results and limitations.

The benchmark freezes source/code/image hashes before running. The `dev` extra includes `openpyxl` for reading the XLSX. The portable outputs are JSON results and a mismatch ledger; the original review workbooks were rendered separately.

```powershell
.\.venv\Scripts\python.exe -m ingrediwise.eval.benchmark_golden prepare --workbook "C:\path\to\Golden Dataset.xlsx" --out .runs\golden-v1
.\.venv\Scripts\python.exe -m ingrediwise.eval.benchmark_golden local --out .runs\golden-v1
```

The prepare command refuses to overwrite an existing frozen run. Use `--out .runs\another-run` consistently for a new experiment. Local mode evaluates the supplied ingredient transcription and the listed photo separately. It uses the existing development rules with `IW_TRUST_UNVERIFIED=1`. Each local photo is extracted once, then analyzed separately for each check.

For Gemini, enter the key using the hidden prompt in the Gemini section. To make it available to the benchmark runner, save it locally:

```powershell
"GOOGLE_API_KEY=$env:GOOGLE_API_KEY" | Set-Content -Encoding utf8 .env.benchmark
.\.venv\Scripts\python.exe -m ingrediwise.eval.benchmark_gemini --out .runs\golden-v1 --interval 6
```

`.env.benchmark` is ignored by Git. The benchmark runner reads its key explicitly; the CLI/frontend load `.env` and the shell environment. Do not paste keys into chat or commit them.

Gemini runs the full graph independently for all photo/profile checks. One scan can make dozens of calls. The historical account hit both a 15-request/minute limit and a 500-request/day limit; pacing cannot overcome a daily cap, so a full run may take several days. Actual quotas depend on the account. Recorded attempts, including failures, are saved after each scan and are not silently rerun. Authentication/quota failures stop the runner. No background continuation or billing changes are installed by these commands.

```powershell
.\.venv\Scripts\python.exe -m ingrediwise.eval.summarize_golden --out .runs\golden-v1
```

Results live in the selected `--out` directory: `frozen.json`, `local_text.json`, `local_photo.json`, `gemini_photo.json`, per-product OCR extracts, Gemini protocol/revision records and `report.json`. Gemini results include callback-level model invocations, usage and paid-tier token estimates. These differ from per-node log counts and an invoice. SDK HTTP retries are not counted separately. Missing usage is flagged; existing chat costs are unavailable without their usage records. Use a new output directory after application changes; frozen hashes deliberately reject an incompatible resume.

The Gemini adapter's structured-response step ends with a user turn, because Gemini rejects assistant-prefilled requests. This compatibility change does not alter ingredient matching rules.

## Verify the code

```powershell
.\.venv\Scripts\python.exe -m pytest .\ingrediwise\tests -q
```

Tests cover existing rules plus provider routing/credential validation, real frontend HTTP wiring, photo-only dispatch, Windows-compatible barcode reading and Gemini's final structured-output user turn. The golden benchmark exercises real Gemini calls separately from these unit tests.

If Windows Application Control blocks a provider DLL, use a policy-approved dependency environment or the normal administrator/IT review process. Do not disable the control or substitute a shim to bypass it. Local unit-test success does not establish live provider availability or hosted CI success.
