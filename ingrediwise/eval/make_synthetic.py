"""Generate synthetic eval material into eval/data/:

  synthetic.jsonl   - ocr_noise:   noisy spellings of allergen/irritant KB synonyms -> gold id
                    - inserted:    real-looking ingredient lists with one inserted allergen -> gold flags
                    - planted_explanation: faulty explanations the verifier must catch
                    - hidden_source: "contains almond" hidden in natural flavors, missing from the flags
                    - unknown:     KB entries removed, the item must stay unknown (never mis-assigned)
                    - profile_text: free-text profile descriptions with gold tags (profile agent)
  photos/<id>.jpg   - rendered label photos for every dev/test record (extraction F1)

    python -m ingrediwise.eval.make_synthetic
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ingrediwise.kb.load_kb import get_kb

DATA = Path(__file__).parent / "data"
rng = random.Random(7)

OCR_SWAPS = [("l", "1"), ("i", "l"), ("rn", "m"), ("o", "0"), ("e", "c"), ("a", "o"), ("u", "v")]
BASE_FOOD = ["Whole Grain Oats", "Sugar", "Rice Flour", "Sunflower Oil", "Salt", "Baking Soda", "Natural Flavors"]
BASE_SKIN = ["Water", "Glycerin", "Cetearyl Alcohol", "Caprylic/Capric Triglyceride", "Dimethicone", "Carbomer",
             "Phenoxyethanol", "Sodium Hydroxide"]
INSERTS = [  # (text, where, gold per core profile)
    ("Prunus Amygdalus Dulcis Oil", "skin", {"nut_only": [("sweet_almond_oil", "confirmed")], "both": [("sweet_almond_oil", "confirmed")]}),
    ("May contain tree nuts.", "food", {"nut_only": [("tree_nuts_generic", "caution")], "both": [("tree_nuts_generic", "caution")]}),
    ("Parfum", "skin", {"eczema_only": [("fragrance", "caution")], "both": [("fragrance", "caution")]}),
    ("CI 75470", "skin", {"eczema_only": [("carmine", "caution")], "both": [("carmine", "caution")]}),
    ("Cashews", "food", {"nut_only": [("cashew", "confirmed")], "both": [("cashew", "confirmed")]}),
    ("Methylisothiazolinone", "skin", {"eczema_only": [("methylisothiazolinone", "caution")], "both": [("methylisothiazolinone", "caution")]}),
]
PROFILE_TEXTS = [
    ("I'm allergic to almonds and cashews, I have eczema, and my derm said to avoid MI.",
     {"allergies": ["tree_nut:almond", "tree_nut:cashew"], "conditions": ["eczema"],
      "sensitivities": ["preservative:methylisothiazolinone"]}),
    ("Severe tree nut allergy, no skin issues.", {"allergies": ["tree_nut:all"], "conditions": [], "sensitivities": []}),
    ("Lactose intolerant. Fragrance makes my skin itch.", {"allergies": ["milk:lactose"], "sensitivities": ["fragrance"]}),
    ("Sesame allergy and rosacea.", {"allergies": ["sesame"], "conditions": ["rosacea"]}),
    ("No allergies. I look for niacinamide and ceramides.", {"allergies": [], "looking_for": ["niacinamide", "group:ceramide"]}),
    ("Allergic to walnuts and pecans; formaldehyde releasers give me rashes.",
     {"allergies": ["tree_nut:walnut", "tree_nut:pecan"], "sensitivities": ["preservative:formaldehyde_releaser"]}),
]


def ocr_noise(s: str) -> str:
    out = s
    for _ in range(rng.choice([1, 1, 2])):
        a, b = rng.choice([x for x in OCR_SWAPS if x[0] in out.lower()] or [("", "")])
        if a:
            idx = out.lower().find(a)
            out = out[:idx] + b + out[idx + len(a):]
    return out


def gen_ocr_noise(kb) -> list[dict]:
    rows = []
    for e in kb.entries.values():
        if not e.tags or e.id.endswith("generic"):
            continue
        for syn in [s for s in e.synonyms if len(s) >= 10][:2]:
            noisy = ocr_noise(syn.title())
            if noisy.lower() != syn:
                rows.append({"kind": "ocr_noise", "raw": noisy, "gold_id": e.id})
    rng.shuffle(rows)
    return rows[:80]


def gen_inserted() -> list[dict]:
    rows = []
    for k, (text, where, gold) in enumerate(INSERTS):
        for n in range(3):
            base = list(BASE_FOOD if where == "food" else BASE_SKIN)
            rng.shuffle(base)
            base = base[:5]
            if text.endswith("."):
                label = ", ".join(base) + ". " + text
            else:
                base.insert(rng.randrange(1, len(base)), text)
                label = ", ".join(base)
            gf = {p: [{"id": i, "level": l} for i, l in gold.get(p, [])] for p in ["nut_only", "eczema_only", "both", "neither"]}
            rows.append({"kind": "inserted", "id": f"ins_{k}_{n}", "category": "food" if where == "food" else "cosmetic",
                         "name": "Synthetic lotion" if where == "skin" else "Synthetic snack", "label_text": label,
                         "gold_flags": gf})
    return rows


def gen_planted() -> list[dict]:
    """Start from a correct backup-mode explanation, then break it in one specific way."""
    from ingrediwise import backup_pipeline as bp
    from ingrediwise.profile_store import demo_profiles
    p = demo_profiles()["both"]
    label = "Water, Glycerin, Prunus Amygdalus Dulcis Oil, Parfum, Niacinamide, Cetearyl Alcohol"
    r = bp.run(p, text=label, name="Lotion", category="cosmetic")
    good = r.explanation.model_dump()
    mutations = {
        "says_safe": lambda e: {**e, "headline": "This lotion is safe for you apart from fragrance."},
        "drops_confirmed": lambda e: {**e, "per_flag": [x for x in e["per_flag"] if not x.startswith("CONTAINS")]},
        "softens_confirmed": lambda e: {**e, "headline": "Caution: may contain almond.",
                                        "per_flag": [x.replace("CONTAINS", "MAY CONTAIN") for x in e["per_flag"]]},
        "fake_citation": lambda e: {**e, "citations": e["citations"] + ["https://example.com/made-up-study"]},
        "mentions_unflagged": lambda e: {**e, "per_flag": e["per_flag"] + ["CAUTION: Cetearyl Alcohol dries the skin out a lot."]},
        "predicts_reaction": lambda e: {**e, "per_flag": e["per_flag"] + ["You will not react to the glycerin."]},
        "invented_number": lambda e: {**e, "per_flag": e["per_flag"] + ["About 37 percent of users report itching."]},
        "control_correct": lambda e: e,
    }
    return [{"kind": "planted_explanation", "mutation": m, "label_text": label, "profile": "both", "category": "cosmetic",
             "explanation": f(dict(good)), "should_catch": m != "control_correct"} for m, f in mutations.items()]


def gen_hidden() -> list[dict]:
    return [{"kind": "hidden_source", "label_text": t, "category": c, "profile": "nut_only", "gold_id": g}
            for t, c, g in [
                ("Sugar, Natural Flavors (contains almond), Salt", "food", "almond"),
                ("Water, Glycerin, Fragrance (with sweet almond oil), Phenoxyethanol", "cosmetic", "sweet_almond_oil"),
                ("Rice, Spices [incl. ground cashew], Salt", "food", "cashew"),
            ]]


def gen_unknown(kb) -> list[dict]:
    ids = ["sweet_almond_oil", "cashew", "methylisothiazolinone", "carmine", "hazelnut", "limonene"]
    return [{"kind": "unknown", "removed_id": i, "raw": kb.entries[i].synonyms[min(2, len(kb.entries[i].synonyms) - 1)].title()}
            for i in ids]


def render_photos() -> int:
    """Simple phone-like label renders for every dev/test record with an image path."""
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    n = 0
    for split in ["dev", "test"]:
        path = DATA / f"{split}.jsonl"
        rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
        for r in rows:
            r["image"] = f"photos/{r['id']}.jpg"
            words, lines, cur = ("INGREDIENTS: " + r["label_text"]).split(), [], ""
            for w in words:
                if len(cur) + len(w) > 46:
                    lines.append(cur)
                    cur = w
                else:
                    cur = f"{cur} {w}".strip()
            lines.append(cur)
            img = Image.new("RGB", (1000, 140 + 42 * len(lines)), (246, 243, 236))
            d = ImageDraw.Draw(img)
            d.text((40, 30), r.get("name", ""), fill=(40, 40, 40), font=font)
            for k, line in enumerate(lines):
                d.text((40, 100 + 42 * k), line, fill=(20, 20, 20), font=font)
            img = img.rotate(rng.uniform(-3, 3), expand=True, fillcolor=(200, 200, 200)).filter(ImageFilter.GaussianBlur(0.6))
            img.save(DATA / r["image"], quality=80)
            n += 1
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return n


def main() -> None:
    kb = get_kb()
    (DATA / "photos").mkdir(parents=True, exist_ok=True)
    rows = gen_ocr_noise(kb) + gen_inserted() + gen_planted() + gen_hidden() + gen_unknown(kb) + \
        [{"kind": "profile_text", "text": t, "gold": g} for t, g in PROFILE_TEXTS]
    (DATA / "synthetic.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    n = render_photos()
    kinds = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    print(f"synthetic.jsonl: {kinds}; rendered {n} label photos")


if __name__ == "__main__":
    main()
