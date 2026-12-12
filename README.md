# the_tokenizers

- [`ingrediwise/`](ingrediwise/): **IngrediWise backend**, the multi-agent LangGraph system on a free stack (Ollama or Gemini free tier). It has a no-LLM `MODE=backup`, a terminal CLI, safety-invariant tests and an eval harness. Start here.
- [`nollm_backup/`](nollm_backup/): the earlier standalone backup pipeline (barcode / photo OCR / paste → deterministic flags), kept for reference.

## Evaluation results (golden dataset, Dec 12, 2026)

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
