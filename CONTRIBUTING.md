# Contributing

Use Python 3.12 or newer and a project-local virtual environment. Install the project with `python -m pip install -e ".[dev]"` using that environment's Python. Setup and model credentials are documented in [RUNNING.md](RUNNING.md).

Create a branch for changes. Before a pull request, run:

```text
python scripts/check_repository.py
python -m pytest -q
python -m pip check
python -m build
```

These tests use local fixtures and mocks. They do not require API keys, paid requests, Ollama downloads or live retailer access. Photo OCR smoke tests need an installed OCR engine and are separate from the unit suite.

Keep `.env`, `.env.benchmark`, `.data/`, `.runs/`, virtual environments, generated workbooks and build artifacts out of commits. `scripts/check_repository.py --staged` checks staged content before committing and reports potential credentials without displaying their values.

Preserve existing image/product IDs and provenance metadata. Changes to ingredient rules or the knowledge base need relevant regression tests and an explanation of their effect. Do not change frozen expected labels to make an implementation pass. Document any adjudicated label corrections as a separate dataset version.

Model comparisons must record model IDs, input images, profiles, prompts/configuration, runtime failures, token usage and cost assumptions. Keep training products separate from evaluation products. An incomplete run must remain labelled incomplete.
