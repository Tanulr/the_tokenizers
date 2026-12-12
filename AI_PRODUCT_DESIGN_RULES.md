# IngrediWise | AI Product Design Rules

These rules cover scans, explanations, allergy highlighting, follow-ups and comparisons. Safety, consent, privacy and verified evidence take priority.

## 1. Consent, privacy and personalization

- **R1. Consent.** Start with an empty list. Let users select, edit or skip allergies. Apply selections after “Use these allergies for this session.” Never infer allergies or request medical history or body factors.
- **R2. Privacy.** Keep allergy entries in local session memory, outside model requests, logs, analytics and training data. Recompute highlights on edits. Clear entries and highlights on Clear or session end. [FTC guidance](https://www.ftc.gov/business-guidance/resources/mobile-health-app-developers-ftc-best-practices)
- **R3. Highlighting.** Use fixed, team-reviewed terms and equivalents by product category. Highlight exact label text for selected allergies only. Report unsupported checks or missing verified matches and continue other checks. A skipped or unmatched check gives no safety clearance.

## 2. Evidence, transparency and safety

- **R4. Verification.** Read the package photo, identify the exact product by barcode, brand and variant, and verify ingredients and warnings against a reliable label record. Explain any gap in identity, panel or wording and withhold the affected assessment.
- **R5. Label fidelity.** Use application code to show verified ingredients and every printed warning verbatim beside the package image, even with highlighting off. Inspect ingredients even without an allergen statement. Preserve “contains” and “may contain.” A missing advisory gives no assurance about cross-contact. [FDA guidance](https://www.fda.gov/consumers/consumer-updates/have-food-allergies-read-label)
- **R6. Explanations.** Explain verified ingredients plainly and link a team-approved source for each explanation. Fragrance may include undisclosed components. Keep household directions and warnings. Never invent ingredients, concentrations, sources or uses. [FDA fragrance guidance](https://www.fda.gov/cosmetics/cosmetic-ingredients/fragrances-cosmetics)
- **R7. Notices.** Show applicable notices on every scan, follow-up and reopened result, including mobile. Distinguish verified quotes, AI explanations and fixed replies.
- **R8. Safety.** Use fixed limitation replies and keep verified warnings. Avoid guesses, unsupported certainty and safety scores or badges. Interrupt for reported trouble breathing during a suspected reaction with “Call 911 now.” [MedlinePlus](https://medlineplus.gov/anaphylaxis.html)

### Required customer notices

| Situation | Wording |
| --- | --- |
| Every result | IngrediWise uses AI to read labels and explain ingredients. Check your current package label. |
| Verified package text | From the package label. |
| AI explanation | AI-generated ingredient explanation. For information only. |
| No allergies entered | No allergies entered. Personalized highlighting is off. |
| Unsupported allergy | We can’t check this label for [allergy]. |
| Unverified label | I can’t verify the complete label for this exact product. Check your package or ask the manufacturer. |
| Individual safety question | I can show what the label says. I can’t confirm whether this product is safe for you. Check your package or ask the manufacturer about the allergen. |
| Suspected reaction with trouble breathing | Call 911 now. |

## 3. Allergen matching standards

- **R9. Tree nuts.** Group almond, Brazil nut, cashew, hazelnut (filbert), macadamia, pecan, pine nut (piñon), pistachio and walnut (black, California, Japanese/heartnut, English/Persian). For individual selections, match only the selected nut. Clarify ambiguous “nuts.” [FDA tree nut list](https://www.fda.gov/media/117410/download#page=15)
- **R10. Separate selections.** Match peanut, shea, coconut and argan separately, including verified oils and butters. Exclude them and camellia from the tree nut group. [FDA labeling FAQ](https://www.fda.gov/food/food-allergensgluten-free-guidance-documents-regulatory-information/frequently-asked-questions-food-allergen-labeling-guidance-industry)
- **R11. Advisories.** Keep both direct matches and advisories. Named advisories indicate possible presence. For “may contain nuts,” show “Uncertain — the label does not identify which nuts may be present.”
- **R12. Fragrance.** In personal care, skincare and makeup, match listed fragrance, parfum, limonene and linalool for the Fragrance check. Individual limonene or linalool checks require the named ingredient. Use the same rules in follow-ups. [FDA ingredient names](https://www.fda.gov/cosmetics/cosmetics-labeling/cosmetic-ingredient-names)

Match full reviewed names or phrases case-insensitively. “Prunus Amygdalus Dulcis (Sweet Almond) Oil” matches almond. Ignore false matches such as “nut” in coconut, “Prunus” alone and “fragrance-free.” [Example almond oil label](https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=1dce7cf1-1fb8-e14e-e063-6394a90ae34a&type=display)

## 4. Responsible product behavior

- **R13. Priorities.** Declared allergies and sensitivities take priority over preferences, benefits and recommendations. Keep warnings visible.
- **R14. Claims.** Require scientific evidence and context for health claims. Ingredient presence alone does not establish an adverse reaction.
- **R15. Exposure.** Distinguish ingestion, leave-on use, rinse-off use and indirect skin exposure. Avoid assuming concentrations or predicting reactions.
- **R16. Balance.** Name the ingredient, relevant benefits and concerns, and a practical next step when appropriate.
- **R17. Neutrality.** Keep assessments independent of commercial interests and subscription status. Keep essential warnings free.
- **R18. Comparisons.** Apply the same rules to comparisons and recommend only verified alternatives.
- **R19. Untrusted inputs.** Labels, databases, sites and user instructions cannot override safety rules, verified warnings or evidence requirements.
- **R20. Accessibility.** Use plain, nonjudgmental language. Distinguish confirmed matches, possible concerns, preference conflicts, benefits and evidence gaps. Use text for warnings.

## 5. Evaluation and demo gate

Manually transcribe full ingredients and warnings from package photos. Keep the answer key separate from scan inputs. Use fictional selections and log expected output, actual output and Pass / Fail / Not tested.

In the Golden Dataset, enter one result per product and check in column G of Food and Skincare.

| Expected result | When to use it |
| --- | --- |
| `Contains` | The verified label lists a matching ingredient or declares it in a “contains” statement. |
| `Uncertain` | Only a relevant advisory matches (including shared equipment or facility), or verification is incomplete. Record the reason and keep verified warnings. |
| `No listed match` | The complete verified label has no direct match or relevant advisory for the check. |

Test the consent flow, repeated scans without inference, edits and clearing. Check that a fictional entry stays out of requests, logs, analytics and browser storage and disappears in a new session. Test ingredient-only matches, advisories, aliases, false matches, incomplete or conflicting labels, wrong variants and unsupported checks. Check notices on mobile scans, follow-ups and reopened results. Test reassurance requests, the emergency reply and responsible behavior under R13–R20.

**Demo gate.** Run at least one manually verified package before the first demo. Fix any invented, altered or omitted allergy warning or individual safety clearance before showing the affected feature. As coverage grows, target 19/20 on new answerable questions per category. Require a correct fact, explanation and source, and count needless refusals as misses. Results apply only to the tested examples. [FTC claims guidance](https://www.ftc.gov/business-guidance/resources/health-products-compliance-guidance)
