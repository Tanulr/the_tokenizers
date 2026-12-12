"""Score an LLM provider and our pipeline on the team's golden dataset (one tree-nut check per food product).

    LLM_PROVIDER=openai python -m ingrediwise.eval.run_golden --golden "Golden Dataset - Food.csv" \
        --images datasets/final_dataset

Methods: direct_text / direct_photo (one LLM call), pipeline_photo (LLM reads the photo, fixed rules
decide), agents_photo (full agent mode). Pipeline flags are scored twice: "nuts" counts only tree-nut
flags, "any" also counts the "unknown ingredient" flags the app shows. The predictions already in the
CSV are never shown to the model.
"""
from __future__ import annotations

import argparse
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel
from rapidfuzz import fuzz

warnings.filterwarnings("ignore")

from ingrediwise import backup_pipeline, llm  # noqa: E402
from ingrediwise.schemas import Profile  # noqa: E402

LABELS = ["Contains", "Uncertain", "No listed match"]
NOT_TREE_NUTS = {"coconut", "shea_butter", "argan_oil"}   # team rule R10
# Wording follows team rules R9-R11; it was not tuned on the answers.
PROMPT = """Check this food label for TREE NUTS: almond, Brazil nut, cashew, hazelnut (filbert), macadamia,
pecan, pine nut, pistachio, walnut. Peanut, coconut, shea and argan are NOT tree nuts here.
- "Contains": the ingredient list or a "contains" statement names a tree nut.
- "Uncertain": no tree nut is listed, but an advisory ("may contain", shared facility or equipment) names nuts or tree nuts.
- "No listed match": neither applies.
Use only what the label says. In evidence, quote the exact label words."""


class Verdict(BaseModel):
    evidence: str
    result: Literal["Contains", "Uncertain", "No listed match"]


def direct(text: str | None, image: bytes | None) -> dict:
    from langchain_core.messages import HumanMessage
    from ingrediwise.agents.extraction_agent import _data_uri
    kind = "vision" if image else "text"
    content = [{"type": "text", "text": PROMPT + (f"\n\nLabel:\n{text}" if text else "")}]
    if image:
        content.append({"type": "image_url", "image_url": {"url": _data_uri(image)}})
    log = []
    v = llm.structured(llm.get_vision_llm() if image else llm.get_text_llm(), Verdict, [HumanMessage(content=content)],
                       log, "golden", kind=kind)
    return {"nuts": v.result, "note": v.evidence, "tokens": sum(e.input_tokens + e.output_tokens for e in log)}


def from_flags(r) -> dict:
    nut = [f for f in r.report.flags if f.ingredient.canonical_id not in NOT_TREE_NUTS
           and any(t.startswith("tree_nut") for t in f.ingredient.tags)]

    def label(flags):
        return "Contains" if any(f.level == "confirmed" for f in flags) else "Uncertain" if flags else "No listed match"
    t = r.totals()
    return {"nuts": label(nut), "any": label(r.report.flags), "tokens": t["input_tokens"] + t["output_tokens"],
            "note": "; ".join(f"{f.ingredient.raw[:40]}[{f.level}]" for f in nut)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--out", default=str(Path(__file__).parent / "results"))
    a = ap.parse_args()
    d = pd.read_csv(a.golden, dtype=str, keep_default_na=False)
    prof = Profile(allergies=["tree_nut:all"])

    def one(row) -> list[dict]:
        pid = row["Product ID"]
        img = next(Path(a.images).glob(f"*/{pid}_*/{row['Ingredient Image Filename']}")).read_bytes()
        text = row["Ingredient List"] + "\n" + row["Ingredient Transcription"]

        def pipeline():
            from ingrediwise.agents.extraction_agent import extract_label
            log = []
            lab = extract_label(img, log)
            read = ", ".join(lab.ingredients) + ". " + ". ".join(lab.traces)
            out = from_flags(backup_pipeline.run(prof, text=read, category="food"))
            out.update(read=read, read_match=round(fuzz.token_sort_ratio(read.lower(), text.lower()), 1),
                       tokens=sum(e.input_tokens + e.output_tokens for e in log))
            return out

        def agents():
            from ingrediwise import graph
            return from_flags(graph.run(prof, image=img, category="food", options=None))
        res = []
        for name, fn in [("direct_text", lambda: direct(text, None)), ("direct_photo", lambda: direct(None, img)),
                         ("pipeline_photo", pipeline), ("agents_photo", agents)]:
            t = time.perf_counter()
            try:
                out = fn()
            except Exception as e:
                out = {"nuts": "ERROR", "note": f"{type(e).__name__}: {e}"[:200]}
            res.append({"product": pid, "gold": row["Expected Result"], "method": name, **out,
                        "sec": round(time.perf_counter() - t, 1)})
        return res

    with ThreadPoolExecutor(5) as ex:
        df = pd.DataFrame([r for rs in ex.map(one, d.to_dict("records")) for r in rs])
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    df.to_csv(out / f"golden_food_{llm.provider()}_{llm.model_name('vision').replace(':', '-')}.csv", index=False)
    print(f"{llm.provider()} text={llm.model_name('text')} vision={llm.model_name('vision')} products={len(d)}")
    for name, g in df.groupby("method", sort=False):
        for col in ["nuts", "any"]:
            if col in g and g[col].notna().any():
                print(f"\n{name} [{col}]: {(g[col] == g.gold).sum()}/{len(g)} correct, "
                      f"median {g.sec.median()} s, {int(g.tokens.fillna(0).sum())} tokens")
                wrong = g[g[col] != g.gold]
                if col == "nuts" or len(wrong) <= 5:
                    for _, w in wrong.iterrows():
                        print(f"   {w['product']}: gold={w.gold} got={w[col]} | {str(w.note)[:160]}")
    rm = df.read_match.dropna()
    print(f"\nphoto reading vs golden text: mean {rm.mean():.1f}, min {rm.min()}")
    print(df[df.read_match < 90][["product", "read_match"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
