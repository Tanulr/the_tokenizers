# IngrediWise

IngrediWise checks food and body-care ingredient labels against a selected allergy or sensitivity profile. It accepts pasted ingredients, label photos and barcodes, and provides a browser interface and command-line interface.

Local mode uses deterministic parsing, normalization and rules. Optional agent mode adds model-based extraction, resolution, explanations and verification through Ollama, OpenAI, Gemini, Anthropic or Google Cloud Vertex AI. The application reports listed matches and uncertainty; it does not determine whether a product is medically safe.

Start with [Quick start](#quick-start) to run the app, [Repository guide](#repository-guide) to understand the folders, or [Dataset and evaluation](#dataset-and-evaluation) for data and measured results. Detailed setup and API-key instructions are in [RUNNING.md](RUNNING.md).

## Quick start

Requires **Python 3.12 or newer**. Installation alone does not make model API calls or download Ollama models.

### Windows PowerShell

```powershell
git clone https://github.com/Tanulr/the_tokenizers.git
cd the_tokenizers
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
$env:IW_TRUST_UNVERIFIED = "1"
.\.venv\Scripts\ingrediwise-web.exe
```

Open **http://localhost:8000**. Choose Tree nuts and Fragrance, select Skin care, and paste `Water, Prunus Amygdalus Dulcis Oil, Parfum`. Development mode identifies the almond ingredient and reports a fragrance caution. Stop the server with Ctrl+C.

`IW_TRUST_UNVERIFIED=1` enables AI-drafted ingredient rules for development. All 209 knowledge-base entries remain unreviewed; results show that limitation. The default is off. Copy `.env.example` only on first setup; do not overwrite existing local settings.

### macOS / Linux

```bash
git clone https://github.com/Tanulr/the_tokenizers.git
cd the_tokenizers
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
cp .env.example .env
IW_TRUST_UNVERIFIED=1 .venv/bin/ingrediwise-web
```

Pasted-text checking needs no OCR installation. The default photo reader uses Tesseract or, on supported Windows systems, the built-in OCR helper. Optional model-based photo readers are configured with `IW_PHOTO_READERS`. See [RUNNING.md](RUNNING.md) for prerequisites and provider commands. `zxing-cpp` is the primary barcode reader; the optional `pyzbar` fallback needs the system ZBar library.

## CLI and model providers

```powershell
.\.venv\Scripts\ingrediwise.exe --text "Water, Prunus Amygdalus Dulcis Oil, Parfum" --category cosmetic --profile both --mode backup -v

$photo = (Get-ChildItem '.\datasets\final_dataset\food\G003_*\*ingredients*' -File).FullName
.\.venv\Scripts\ingrediwise.exe --photo $photo --photo-only --category food --profile nut_only --mode backup --json-out .runs\cereal.json
```

Use `--photo-only` for image comparisons: it prevents barcode/database substitution. The original launchers, `python -m ingrediwise.cli` and `python Frontend/server.py`, still work.

Both CLI and frontend load the repository's ignored `.env`; shell variables take precedence. For Gemini, set `GOOGLE_API_KEY`, `MODE=agents` and `LLM_PROVIDER=gemini`, then restart the server. Cloud mode shows a data notice before scanning. Keep keys out of Git. [RUNNING.md](RUNNING.md) has commands for Gemini, Claude, Vertex AI and Ollama.

## Current workflow

```mermaid
flowchart LR
    A[Text, photo or barcode] --> B[Lookup or extraction]
    B --> C[Parse, normalize and apply rules]
    C --> D[Food or skin analysis]
    D --> E{Unknown ingredients?}
    E -->|Yes| F[Candidate selection and resolver]
    F --> D
    E -->|No or resolution finished| G[Explanation]
    G --> H[Verifier]
    H -->|One rewrite allowed| G
    H --> I[Finalize]
```

This diagram describes agent mode. Local mode uses extraction, rules and a template explanation. Deterministic checks enforce the application's flag constraints. The current agent graph can make many model invocations per scan; the proposed 1–3-call design has not been implemented or benchmarked.

## Repository guide

The active application is split between `Frontend/` and `ingrediwise/`. The dataset and evaluation code support experiments; `nollm_backup/` is an earlier standalone implementation. You do not need to run every folder to use the app.

```text
the_tokenizers/
  Frontend/                  Browser interface, HTTP server and backend adapter
  ingrediwise/               Active Python backend and command-line interface
    agents/                  Model prompts and agent implementations
    tools/                   OCR, lookup, parsing, matching and output checks
    kb/                      Ingredient knowledge base and review checklist
    eval/                    Evaluation runners and benchmark preparation
      data/                  Development/test cases, profiles and fixture photos
    tests/                   Automated tests for the backend and browser API
    docs/                    Backend documentation images
  datasets/
    final_dataset/           Final product images, index and source metadata
      food/                  30 grocery product folders, G001-G030
      body_care/             30 body-care product folders, B001-B030
  docs/                      Benchmark methodology and recorded results
  Deliverables/              Project presentation material
  scripts/                   Repository checks and built-package smoke check
  .github/workflows/         Automated GitHub checks
  nollm_backup/              Earlier standalone rules/OCR application
```

The tree above shows project content. Local environments, caches, databases and experiment outputs are described separately below because they are generated and ignored by Git.

### Browser interface: `Frontend/`

This is a plain HTML/CSS/JavaScript interface served by Python; there is no separate Node.js installation or frontend build step.

| File | What it does |
| --- | --- |
| [`index.html`](Frontend/index.html) | Renders profile selection, text/barcode/photo input, ingredient results and follow-up questions. |
| [`server.py`](Frontend/server.py) | Serves the page and HTTP endpoints, including `/api/config`, `/api/scan` and `/api/ask`. The `ingrediwise-web` command starts this server. |
| [`engine_adapter.py`](Frontend/engine_adapter.py) | Converts browser selections and uploaded photos into backend inputs, then converts backend results into the response format displayed by the UI. |
| [`FRONTEND_README.md`](Frontend/FRONTEND_README.md) | Explains the screens, request/response formats and frontend behavior. |

A browser scan follows `index.html -> server.py -> engine_adapter.py -> ingrediwise`. The adapter selects the rules pipeline or agent graph from the runtime configuration.

### Active backend: `ingrediwise/`

Both the browser and CLI use this package. The `backup` mode here is the active rules pipeline; it is different from the historical `nollm_backup/` folder.

| File or folder | What it contains and when to use it |
| --- | --- |
| [`cli.py`](ingrediwise/cli.py) | Terminal entry point for text, barcode and photo scans, profile onboarding and JSON result export. |
| [`backup_pipeline.py`](ingrediwise/backup_pipeline.py) | Rules pipeline: obtain label text, parse and normalize ingredients, match the profile and produce a template explanation. Photo extraction can still use a cloud reader if explicitly configured. |
| [`graph.py`](ingrediwise/graph.py) | LangGraph routing for agent mode: extraction, analysis, resolution, explanation, verification and finalization. Start here to understand node connections and repeated model calls. |
| [`config.py`](ingrediwise/config.py) | Environment settings for mode, providers, model names, photo-reader order, timeouts and storage paths. |
| [`llm.py`](ingrediwise/llm.py) | Model-provider adapters and shared model-call/structured-output handling. |
| [`schemas.py`](ingrediwise/schemas.py) | Shared data models for profiles, products, ingredient matches, reports, explanations and per-scan log entries. |
| [`profile_store.py`](ingrediwise/profile_store.py) | Loads demonstration profiles and saves user-confirmed CLI profiles to the local SQLite database. |
| [`agents/`](ingrediwise/agents/) | Extraction, onboarding, coordinator, resolver, food/skin analysis, explanation and verifier agents. `prompts.py` contains their prompts; shared helpers live alongside them. |
| [`tools/`](ingrediwise/tools/) | Reusable operations called by the rules pipeline and agents; see the breakdown below. |
| [`kb/`](ingrediwise/kb/) | Ingredient definitions, aliases, tags, evidence and source links. `seed_ingredients.json` is the seed data; `load_kb.py` loads it into SQLite; `REVIEW.md` tracks human review. |
| [`tests/`](ingrediwise/tests/) | Automated checks for parsing, normalization, matching, output constraints, profiles, provider handling, photo readers, benchmark reporting and the frontend API. |
| [`docs/`](ingrediwise/docs/) | Images used by backend documentation, including a screenshot. This is separate from the root `docs/` benchmark documentation. |
| [`README.md`](ingrediwise/README.md) | Detailed backend usage, architecture, evaluation notes and implementation limitations. |

The knowledge base is ingredient reference data, not the product-image dataset. Its entries are AI-drafted and currently unreviewed; review [`kb/REVIEW.md`](ingrediwise/kb/REVIEW.md) before treating them as verified evidence.

Inside `tools/`, the main responsibilities are:

| Files | Responsibility |
| --- | --- |
| `barcode.py`, `lookup.py`, `web.py` | Decode barcodes and retrieve product records. Barcode lookup uses a local cache and external product databases; optional web lookup searches manufacturer sources. These are runtime lookups, separate from how the retailer-image dataset was collected. |
| `extract.py`, `ocr.py`, `windows_ocr.py`, `windows_ocr.ps1` | Read ingredient sections from photos with local OCR, including the Windows helper. Model-based photo extraction is also available through the configured readers and extraction agent. |
| `parse.py`, `normalize.py` | Separate ingredients and advisory statements, then map spelling variants and aliases to knowledge-base candidates. |
| `rules.py`, `kb_tools.py` | Match ingredients against the selected profile and expose knowledge-base search helpers. |
| `explain.py`, `checks.py` | Generate template explanations and enforce grounding, flag and language constraints. |

### Product images: `datasets/final_dataset/`

This is the final image dataset, organized by category and then by product. It is not a runtime cache, a model-training checkpoint or a directory of benchmark predictions.

| Path | What it contains |
| --- | --- |
| [`products.csv`](datasets/final_dataset/products.csv) | Product index. Use the `folder` column to locate each product relative to `final_dataset/`. |
| [`food/`](datasets/final_dataset/food/) | One folder per grocery product, identified by `G001` through `G030`. |
| [`body_care/`](datasets/final_dataset/body_care/) | One folder per body-care product, identified by `B001` through `B030`. |
| `<product>/metadata.json` | Product identity, retailer/source URLs, collection date, barcode status and a mapping from image filenames to label views. |
| `<product>/01_...`, `02_...`, etc. | Original retailer images. Front, barcode, ingredient and nutrition views are kept together for the same product. A single image may serve several views without being stored twice. |
| [`README.md`](datasets/final_dataset/README.md) | Metadata field definitions, duplicate handling, image limitations and a Python example for reading the dataset. |

For image experiments, select the ingredient view using `metadata.json` or the golden workbook's image filename. Some ingredient panels are incomplete; use the benchmark notes when interpreting results. The separate `Golden Dataset.xlsx` contains transcriptions, expected categories and supplied chat predictions; it is not bundled with the installable package.

### Evaluations: `ingrediwise/eval/`

This folder contains runners and test inputs. Results are written to output folders; they do not replace the source images or golden answers.

| File or folder | Purpose |
| --- | --- |
| [`data/`](ingrediwise/eval/data/) | Small development, test and synthetic cases (`*.jsonl`), demonstration profiles (`profiles.json`) and fixture photos (`photos/`). These are separate from the 60-product retailer dataset. |
| [`run_eval.py`](ingrediwise/eval/run_eval.py) | Runs development/test evaluations, optional model baselines and ablations. Writes CSV results under the ignored `ingrediwise/eval/results/` directory. |
| [`make_synthetic.py`](ingrediwise/eval/make_synthetic.py) | Generates synthetic evaluation cases for controlled checks. |
| [`benchmark_golden.py`](ingrediwise/eval/benchmark_golden.py) | Freezes workbook cases and image/code hashes, then runs separate local-text and local-photo baselines. Text mode uses workbook transcriptions; photo mode uses local OCR. |
| [`benchmark_gemini.py`](ingrediwise/eval/benchmark_gemini.py) | Runs the frozen photo cases through the Gemini agent graph, paces calls and records predictions, usage and estimated costs. It supplies the image, product name/category and profile, without the workbook transcription or expected answer. Vision failure can trigger local OCR fallback. |
| [`summarize_golden.py`](ingrediwise/eval/summarize_golden.py) | Reads saved benchmark results and produces a JSON report with metrics, mismatches and causes. It does not make model calls. |
| [`run_golden.py`](ingrediwise/eval/run_golden.py) | Separate food/tree-nut CSV runner comparing direct model text/photo predictions, model extraction plus rules, and the full agent graph. It is distinct from the 90-check workbook benchmark. |

Use [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) for the frozen workbook benchmark protocol and reproduction commands. Provider-backed runners can make paid API calls; preparing cases and summarizing existing results do not.

### Documentation, deliverables and repository tooling

| Path | Purpose |
| --- | --- |
| [`docs/`](docs/) | Recorded benchmark methodology, results, costs, caveats and reproduction commands in `BENCHMARKS.md`. |
| [`Deliverables/`](Deliverables/) | Presentation material, currently `IngrediWise_Visual_Demo.pdf`; not needed to run the app. |
| [`scripts/check_repository.py`](scripts/check_repository.py) | Checks prospective repository contents for credential patterns, generated files, oversized files and invalid JSON. It does not stage or commit changes. |
| [`scripts/smoke_package.py`](scripts/smoke_package.py) | Installs a built wheel into project-local scratch space and checks packaged assets, rules and the browser scan endpoint. Run after building the package. |
| [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | GitHub Actions checks for installation, dependencies, repository content, offline tests, CLI entry points, package builds and the installed-wheel smoke check. |
| [`nollm_backup/`](nollm_backup/README.md) | Earlier standalone application with its own CLI, OCR, rules, knowledge base, profiles and evaluation scripts. Retained for reference; the active app does not import it. |
| [`RUNNING.md`](RUNNING.md) | Detailed installation, environment variables, API keys, browser/CLI commands and provider switching. |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Development workflow and checks before a pull request. |
| [`AI_PRODUCT_DESIGN_RULES.md`](AI_PRODUCT_DESIGN_RULES.md) | Product requirements for consent, label fidelity, evidence, notices and result wording. Read alongside implementation limitations. |
| [`PROPOSAL.md`](PROPOSAL.md), [`Short_status.md`](Short_status.md) | Original project proposal and user-journey/status notes. These describe design context and may include plans beyond the current implementation. |
| [`pyproject.toml`](pyproject.toml), [`MANIFEST.in`](MANIFEST.in) | Package metadata, dependencies, command entry points, test configuration and distribution contents. |
| [`requirements-dev.txt`](requirements-dev.txt), [`ingrediwise/requirements.txt`](ingrediwise/requirements.txt) | Development and backend dependency declarations. The root quick start installs the project and development extras through `pyproject.toml`. |
| [`.env.example`](.env.example), [`.gitignore`](.gitignore), [`.gitattributes`](.gitattributes) | Configuration template, local/generated-file exclusions and Git file-handling settings. |

### Local data and generated folders

These may appear after setup, scans, builds or evaluations. They are ignored by Git and are not additional source datasets.

| Path | Contents and handling |
| --- | --- |
| `.env`, `.env.benchmark` | Local credentials/settings; the Gemini benchmark runner reads its key from `.env.benchmark`. Keep these private. Only `.env.example` belongs in Git. |
| `.venv/` | Project Python environment and installed dependencies. The root quick start uses this environment; an older `ingrediwise/.venv/` may also exist locally. |
| `ingrediwise/.data/` | Default runtime storage: `ingrediwise.sqlite` holds the loaded knowledge base, cached lookup records and confirmed CLI profiles; `ocr_tmp/` can hold temporary Windows OCR files. `IW_DATA_DIR` and `IW_DB_PATH` can override these paths. This is not disposable evaluation output if you need saved profiles. |
| `.runs/` | Saved experiments and exports. The existing `.runs/golden-2026-12-12/` contains frozen cases, local/Gemini predictions, protocols, OCR outputs and usage records. Preserve a run folder when you need its results. |
| `ingrediwise/eval/results/` | Generated CSV outputs from evaluation runners; separate from the frozen workbook runs in `.runs/`. |
| `.cache/`, `.pytest_cache/`, `__pycache__/` | Test scratch files, caches and compiled Python files; can be regenerated. |
| `build/`, `dist/`, `*.egg-info/` | Packaging output and metadata. `dist/` contains built wheels/source archives; these are not the working source code. |

For a first run, focus on `Frontend/`, `ingrediwise/`, `.env` and the root `.venv/`. Add `datasets/final_dataset/` when scanning the collected products, and use `ingrediwise/eval/` plus `.runs/` for benchmarking.

## Dataset and evaluation

[`datasets/final_dataset/`](datasets/final_dataset/README.md) contains **60 products and 195 original retailer images**, one folder per product, ingredient/barcode views, food nutrition panels and provenance metadata. Images retain their retailer provenance; they are not generated photos.

The separate golden workbook has **90 checks across those 60 products**:

| Method | Attempted | Matches | Accuracy |
| --- | ---: | ---: | ---: |
| Supplied GPT 5.6 chat predictions | 90 | 82 | 91.1% |
| Supplied Claude chat predictions | 90 | 84 | 93.3% |
| Local rules on supplied text | 90 | 41 | 45.6% |
| Local OCR and rules | 90 | 31 | 34.4% |
| Gemini agent application, incomplete food subset | 19 | 3 | 15.8% of attempted checks |

The Gemini row includes three runtime failures and is not comparable to a completed 90-check run. Original chat prompts/settings were not supplied. These measure application/category agreement, not medical validation or an isolated ranking of model quality. See the [benchmark protocol, costs, error analysis and reproduction commands](docs/BENCHMARKS.md).

Known problems include broad uncertainty for unknown ingredients, incomplete aliases, a Contains/May contain boundary error, OCR failures and excessive agent round trips. Frozen gold labels were retained, including flagged review candidates.

## Development

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/check_repository.py
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m build
```

CI runs offline tests, content checks, entry-point checks and package builds on Linux and Windows. Hosted CI results become available after pushing; local validation does not establish a successful hosted run.

See the [repository guide](#repository-guide) for the source/output folder map and [CONTRIBUTING.md](CONTRIBUTING.md) for development and pull-request checks.

## Additional upstream OpenAI evaluation reports

These results were reported in the pulled upstream documentation and were not rerun while resolving the merge. See the backend README for methodology and caveats.

60 real products (30 food, 30 skincare), 90 checks: tree nuts on all 60, fragrance on the 30 skincare products.
39 of the 90 checks should give a warning.

| Method | Accuracy | Recall | Precision |
|---|---|---|---|
| **OpenAI `gpt-5.4-mini`, from label photos** | **92.2%** (83/90) | **89.7%** (35/39) | 97.2% (35/36) |
| **The app, from label photos** (OpenAI reads, our rules decide) | 86.7% (78/90) | 89.7% (35/39) | 85.4% (35/41) |
| OpenAI, from the golden text | 96.7% (87/90) | 97.4% (38/39) | 95.0% (38/40) |

Three products (B009, B017, B027) have photos that don't show the full ingredient list. Without them, OpenAI from
photos scores 97.6% accuracy (82/84) and 97.2% recall (35/36). The app's lower accuracy comes mostly
from coconut, shea and argan, which it still shows as "uncertain" for tree nuts. Details and limits: [`ingrediwise/README.md`](ingrediwise/README.md#golden-dataset-results-openai-dec-12-2026).

### Model comparison on the golden text

The same 90 checks, answered from the human-checked label text:

| | OpenAI API (`gpt-5.4-mini`) | Claude Chat | GPT 5.6 |
|---|---|---|---|
| **Accuracy** | **96.7%** (87/90) | 93.3% (84/90) | 91.1% (82/90) |
| **Precision** | **95.0%** (38/40) | 90.2% (37/41) | 86.4% (38/44) |
| **Recall** | **97.4%** (38/39) | 94.9% (37/39) | **97.4%** (38/39) |
| Food: tree nuts (30) | 29 | 29 | 27 |
| Skincare: tree nuts (30) | 28 | 25 | 25 |
| Skincare: fragrance (30) | 30 | 30 | 30 |

The Claude and GPT 5.6 answers come from the team's golden files and may have used a different prompt. The test set is
small: OpenAI and Claude are 3 answers apart.
