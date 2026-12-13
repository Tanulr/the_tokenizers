# Golden-label benchmark

The user-supplied golden workbook has 90 checks across 60 products: 30 food/tree-nut checks, 30 body-care/tree-nut checks and 30 body-care/fragrance checks. The two body-care checks share a product and photo. This is a convenience sample, not 90 independent products.

## Recorded results, December 12, 2026

| Method | Checks attempted | Exact category matches | Accuracy |
| --- | ---: | ---: | ---: |
| GPT 5.6 chat, supplied predictions | 90 | 82 | 91.1% |
| Claude chat, supplied predictions | 90 | 84 | 93.3% |
| Local rules on supplied transcription | 90 | 41 | 45.6% |
| Local OCR and rules | 90 | 31 | 34.4% |
| Gemini 3.5 Flash-Lite agent application, incomplete | 19 | 3 | 15.8% of attempted checks |

The Gemini run covers only the first 19 food checks. It produced 14 Uncertain results, 2 Contains results and 3 runtime errors. It made 440 observed model invocations. Successful scans averaged 25.3 invocations, with a range of 8–40. SDK HTTP retries are not separately counted. These are results of the complete application, including its rules and orchestration; they do not isolate the model's capability.

The Gemini run stopped after per-minute and 500-request daily free-tier limits. A subsequent background continuation encountered a local Windows Application Control DLL block before making further API checks. It is not a completed 90-check Gemini result. Changing model settings or packaging the repository does not complete the missing checks.

On the same first 19 checks, the supplied GPT and Claude predictions match 17 and 19 labels respectively; local text rules match 7 and local OCR/rules match 6. Original chat prompts, settings, rationale and usage were not supplied, so this is not a controlled API-to-API comparison.

## Scoring and costs

Profiles check either `tree_nut:all` or fragrance alone. Development mode uses `IW_TRUST_UNVERIFIED=1`. A non-trace confirmed/caution flag maps to Contains; any remaining flag maps to Uncertain; no flags maps to No listed match. Runtime errors count as incorrect. This is category agreement, not a medical-safety or full-transcription-accuracy metric.

Local mode makes no model API calls. Recorded Gemini usage corresponds to approximately **$0.1850 at published paid-tier token rates**, plus approximately $0.0079 for two setup attempts. Four scored scans have incomplete usage, so this is a known-token estimate, not an invoice. The observed free tier may charge zero. Existing chat costs were not supplied. Rates were checked on December 12, 2026: [Google pricing](https://ai.google.dev/gemini-api/docs/pricing).

## Observed limitations

- Unknown ingredients generate broad uncertainty, even when no target match was identified. There are 46 text checks where gold says No listed match and the application says Uncertain.
- Photo OCR changes the predicted category on 15 checks relative to the supplied transcription. Three body-care photos fail extraction, affecting six checks.
- G019's Contains declaration consumes a following May contain section during text parsing, incorrectly promoting cross-contact to ingredient presence.
- `treenuts` remains unresolved in G027 even when the Uncertain category matches. Correct categories do not guarantee correct evidence extraction.
- Ingredient aliases and coconut/shea classification differ from the supplied gold policy. The knowledge base is AI-drafted and unreviewed.
- G023 is a gold-review candidate: the supplied image lists peanut/crustacean cross-contact, with no visible tree-nut declaration. The supplied Contains answer was retained in all scores.

Proposed improvements include a batch resolver, fewer agent round trips, one extraction shared across profiles and separate label-presence/review outputs. These improvements are not implemented or benchmarked in this release.

## Reproduce a new run

Use a local copy of the golden workbook; it is not bundled with the Python package. The retailer images and metadata are in `datasets/final_dataset/`.

```powershell
.\.venv\Scripts\python.exe -m ingrediwise.eval.benchmark_golden prepare --workbook "C:\path\to\Golden Dataset.xlsx" --out .runs\golden-v1
.\.venv\Scripts\python.exe -m ingrediwise.eval.benchmark_golden local --out .runs\golden-v1
.\.venv\Scripts\python.exe -m ingrediwise.eval.summarize_golden --out .runs\golden-v1 --report .runs\golden-v1\report.json
```

Optional Gemini execution, after configuring credentials:

```powershell
.\.venv\Scripts\python.exe -m ingrediwise.eval.benchmark_gemini --out .runs\golden-v1 --interval 6
```

The runner preserves completed attempts and stops on authentication/quota errors. Pacing cannot overcome a daily quota. Use a new output directory after application changes; frozen code/image hashes intentionally reject an incompatible resume. No scheduled or background execution is installed by the repository.

The portable output is JSON: frozen cases/protocol, per-product OCR data, per-scan predictions, model-call usage and a summary/mismatch ledger. The one-off review workbooks from the original experiment were rendered separately and are not required by the application or CI.
