# the_tokenizers

- [`ingrediwise/`](ingrediwise/): **IngrediWise backend**, the multi-agent LangGraph system on a free stack (Ollama or Gemini free tier). It has a no-LLM `MODE=backup`, a terminal CLI, safety-invariant tests and an eval harness. Start here.
- [`nollm_backup/`](nollm_backup/): the earlier standalone backup pipeline (barcode / photo OCR / paste → deterministic flags), kept for reference.

- [`datasets/final_dataset/`](datasets/final_dataset/README.md): Final dataset of 30 grocery and 30 body-care products, with 195 original retailer images, one folder per product, product metadata with source URLs, and a product index.
