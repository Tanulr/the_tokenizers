"""Evaluate IngrediWise.

    python -m ingrediwise.eval.run_eval --split dev --mode backup
    python -m ingrediwise.eval.run_eval --split dev --mode agents --baseline --ablation --profile-mapping

Every case x profile is run with category "unknown" (as for a pasted list or photo) so routing
is tested too. Tables: per-category flag metrics, normalization, extraction, routing, verifier
catch rate, hallucination checks, tokens and latency (p50/p95), first failing stage for every
miss. CSVs go to eval/results/.
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")

from ingrediwise import config  # noqa: E402
from ingrediwise.kb.load_kb import KB, get_kb, norm  # noqa: E402
from ingrediwise.profile_store import demo_profiles  # noqa: E402
from ingrediwise.schemas import LEVEL_RANK, Explanation, ScanResult  # noqa: E402
from ingrediwise.tools.checks import check_explanation  # noqa: E402
from ingrediwise.tools.rules import allergy_hits, prefix_hits  # noqa: E402

HERE = Path(__file__).parent
DATA, RESULTS = HERE / "data", HERE / "results"
SKIN_FAMILIES = ("fragrance", "contact_allergen", "irritant", "dye", "preservative")


def load(split: str) -> list[dict]:
    return [json.loads(l) for l in (DATA / f"{split}.jsonl").read_text().splitlines() if l.strip()]


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def p95(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))] if xs else None


# ---------------------------------------------------------------- engines
def make_engine(mode: str, options: dict | None = None):
    if mode == "agents" or options is not None:
        from ingrediwise import graph
        return lambda profile, **kw: graph.run(profile, options=options, **kw)
    from ingrediwise import backup_pipeline
    return backup_pipeline.run


def pred_flags(r: ScanResult) -> dict[str, str]:
    out: dict[str, str] = {}
    for f in r.report.flags:
        cid = f.ingredient.canonical_id
        if cid and LEVEL_RANK[f.level] > LEVEL_RANK.get(out.get(cid, ""), 0):
            out[cid] = f.level
    return out


def is_allergen(entry_id: str) -> bool:
    e = get_kb().entries.get(entry_id)
    return bool(e) and any(not t.startswith(SKIN_FAMILIES) and not t.startswith(("group:", "hidden_source"))
                           for t in e.tags)


# ---------------------------------------------------------------- first failing stage
def first_failing_stage(case: dict, gold_id: str, r: ScanResult, profile, extracted: bool = False) -> str:
    kb = get_kb()
    e = kb.entries.get(gold_id)
    if e is None:
        return "KB tags (gold id not in KB)"
    label = norm(case["label_text"])
    syns = [norm(s) for s in [e.common_name, *e.synonyms]]
    on_label = any(s and s in label for s in syns)
    items = [norm(x.raw) for x in r.resolved]
    if extracted and not any(any(s in it for s in syns) for it in items):
        return "lookup/extraction"
    if not on_label and not any(gold_id == x.canonical_id for x in r.resolved):
        return "normalize (KB lacks this spelling)"
    if gold_id not in {x.canonical_id for x in r.resolved}:
        return "parse" if not any(any(s in it for s in syns) for it in items) else "normalize"
    wanted = profile.allergies + profile.sensitivities + profile.conditions
    if not wanted:
        return "profile"
    rule_ids = {f.ingredient.canonical_id for f in r.rules_flags}
    hit_tags = any(allergy_hits(a, t) for a in profile.allergies for t in e.tags) or \
        any(prefix_hits(s, t) for s in profile.sensitivities for t in e.tags)
    if gold_id not in rule_ids:
        return "rules" if hit_tags or profile.conditions else "KB tags"
    if gold_id not in pred_flags(r):
        return "verifier/finalize"
    return "rules (level)"


# ---------------------------------------------------------------- main eval
def run_cases(cases, mode, profiles, options=None, use_photos=False, label="") -> pd.DataFrame:
    engine = make_engine(mode, options)
    rows = []
    for c in cases:
        for pname, gold in c["gold_flags"].items():
            if pname not in profiles:
                continue
            prof = profiles[pname]
            kw = dict(profile_name=pname, category="unknown", name=c.get("name"))
            photo = DATA / c["image"] if use_photos and c.get("image") else None
            t = time.perf_counter()
            try:
                if photo and photo.exists():
                    r = engine(prof, image=photo.read_bytes(), **kw)
                else:
                    r = engine(prof, text=c["label_text"], **kw)
            except Exception as ex:
                rows.append({"config": label, "case": c["id"], "profile": pname, "category": c["category"],
                             "error": f"{ex.__class__.__name__}: {ex}"[:200]})
                continue
            wall = (time.perf_counter() - t) * 1000
            g = {x["id"]: x["level"] for x in gold}
            p = pred_flags(r)
            tp = [i for i in g if i in p]
            fn = [i for i in g if i not in p]
            fp = [i for i in p if i not in g]
            gold_ing = set(c.get("gold_ingredients", []))
            res_ids = {x.canonical_id for x in r.resolved if not x.is_trace}
            expl_issues = check_explanation(r.explanation, r.report.flags, r.report.highlights, r.resolved)
            t_ = r.totals()
            rows.append({
                "config": label, "case": c["id"], "profile": pname, "category": c["category"],
                "routed": r.product.category, "routing_ok": r.product.category == c["category"],
                "gold": len(g), "tp": len(tp), "fn": len(fn), "fp": len(fp),
                "allergen_gold": sum(is_allergen(i) for i in g), "allergen_tp": sum(is_allergen(i) for i in tp),
                "level_ok": sum(g[i] == p[i] for i in tp),
                "unknown_flags": sum(1 for f in r.report.flags if not f.ingredient.canonical_id),
                "norm_gold": len(gold_ing), "norm_ok": len(gold_ing & res_ids),
                "halluc_fail": int(bool(expl_issues)), "llm_calls": t_["llm_calls"],
                "tokens": t_["input_tokens"] + t_["output_tokens"], "latency_ms": round(wall),
                "missed": ";".join(f"{i}@{first_failing_stage(c, i, r, prof, bool(photo))}" for i in fn),
                "false_alarms": ";".join(fp), "level_diff": ";".join(f"{i}:{g[i]}->{p[i]}" for i in tp if g[i] != p[i]),
                "extracted_items": len([x for x in r.resolved if not x.is_trace]) if photo else None,
            })
    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame, by: str = "category") -> pd.DataFrame:
    ok = df[df["error"].isna()] if "error" in df else df
    if "latency_ms" not in ok or ok.empty:
        return pd.DataFrame()
    out = []
    for key, g in list(ok.groupby(by)) + [("ALL", ok)]:
        lat = list(g["latency_ms"])
        out.append({by: key, "runs": len(g),
                    "allergen_recall%": pct(g.allergen_tp.sum(), g.allergen_gold.sum()),
                    "flag_recall%": pct(g.tp.sum(), g.gold.sum()),
                    "flag_precision%": pct(g.tp.sum(), g.tp.sum() + g.fp.sum()),
                    "level_acc%": pct(g.level_ok.sum(), g.tp.sum()),
                    "norm_acc%": pct(g.norm_ok.sum(), g.norm_gold.sum()),
                    "routing%": pct(g.routing_ok.sum(), len(g)),
                    "halluc_fail": int(g.halluc_fail.sum()),
                    "unknown_flags": int(g.unknown_flags.sum()),
                    "llm_calls": int(g.llm_calls.sum()), "tokens": int(g.tokens.sum()),
                    "p50_ms": round(statistics.median(lat)) if lat else None, "p95_ms": p95(lat)})
    return pd.DataFrame(out)


def stage_table(df: pd.DataFrame) -> pd.DataFrame:
    stages = {}
    for m in df["missed"].dropna():
        for x in filter(None, m.split(";")):
            s = x.split("@", 1)[1]
            stages[s] = stages.get(s, 0) + 1
    return pd.DataFrame(sorted(stages.items(), key=lambda kv: -kv[1]), columns=["first_failing_stage", "misses"])


# ---------------------------------------------------------------- synthetic
def synthetic_tables(mode: str, profiles) -> dict[str, pd.DataFrame]:
    path = DATA / "synthetic.jsonl"
    if not path.exists():
        return {}
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    from ingrediwise.agents.verifier_agent import deterministic_audit, verify
    from ingrediwise.tools.normalize import normalize
    out = {}

    noise = [r for r in rows if r["kind"] == "ocr_noise"]
    if noise:
        exact = sum(normalize(r["raw"], use_fuzzy=False)[0].canonical_id == r["gold_id"] for r in noise)
        fuzzy = sum(r["gold_id"] in [x.canonical_id for x in normalize(r["raw"])] for r in noise)
        wrong = sum(all(x.canonical_id not in (None, r["gold_id"]) for x in normalize(r["raw"])) for r in noise)
        out["ocr_noise_normalization"] = pd.DataFrame([{"cases": len(noise), "exact_only%": pct(exact, len(noise)),
                                                        "exact+fuzzy%": pct(fuzzy, len(noise)),
                                                        "mis-assigned": wrong}])

    ins = [dict(r, id=r["id"], gold_ingredients=[]) for r in rows if r["kind"] == "inserted"]
    if ins:
        df = run_cases(ins, "backup", {k: profiles[k] for k in ["nut_only", "eczema_only", "both", "neither"]},
                       label="inserted")
        out["inserted_allergens (backup)"] = summarize(df).drop(columns=["norm_acc%"])

    planted = [r for r in rows if r["kind"] == "planted_explanation"]
    if planted:
        from ingrediwise import backup_pipeline as bp
        res = []
        for r in planted:
            prof = profiles[r["profile"]]
            base = bp.run(prof, text=r["label_text"], category=r["category"], name="Lotion")
            expl = Explanation.model_validate(r["explanation"])
            if mode == "agents":
                v = verify(r["label_text"], prof, r["category"], base.report, expl, base.resolved, [], use_llm=True)
                caught = bool(v.issues) or v.action != "approve"
            else:
                issues, _ = deterministic_audit(r["label_text"], prof, r["category"], base.report, expl, base.resolved)
                caught = bool(issues)
            res.append({"mutation": r["mutation"], "should_catch": r["should_catch"], "caught": caught})
        d = pd.DataFrame(res)
        sc = d[d.should_catch]
        out["verifier_planted_explanations"] = pd.concat([d, pd.DataFrame([{
            "mutation": "CATCH RATE", "should_catch": len(sc), "caught": f"{pct(sc.caught.sum(), len(sc))}% "
            f"(false alarms on correct text: {int(d[~d.should_catch].caught.sum())})"}])])

    hidden = [r for r in rows if r["kind"] == "hidden_source"]
    if hidden:
        from ingrediwise import backup_pipeline as bp
        res = []
        for r in hidden:
            prof = profiles[r["profile"]]
            full = bp.run(prof, text=r["label_text"], category=r["category"])
            rep = full.report.model_copy(deep=True)
            rep.flags = [f for f in rep.flags if f.ingredient.canonical_id != r["gold_id"]]   # planted miss
            _, added = deterministic_audit(r["label_text"], prof, r["category"], rep, full.explanation, full.resolved)
            res.append({"label": r["label_text"][:60], "pipeline_flags_it": r["gold_id"] in pred_flags(full),
                        "verifier_catches_when_missing": r["gold_id"] in {f.ingredient.canonical_id for f in added}})
        out["hidden_sources"] = pd.DataFrame(res)

    unk = [r for r in rows if r["kind"] == "unknown"]
    if unk:
        kb = get_kb()
        res = []
        for r in unk:
            ents = {k: v for k, v in kb.entries.items() if k != r["removed_id"]}
            syn = {s: [i for i in ids if i != r["removed_id"]] for s, ids in kb.synonyms.items()}
            kb2 = KB(ents, {s: v for s, v in syn.items() if v})
            got = [x.canonical_id for x in normalize(r["raw"], kb=kb2)]
            res.append({"raw": r["raw"], "removed": r["removed_id"], "result": got,
                        "kept_unknown": got == [None]})
        out["unknown_ingredients (entry removed)"] = pd.DataFrame(res)

    prof_rows = [r for r in rows if r["kind"] == "profile_text"]
    out["_profile_rows"] = prof_rows   # used by --profile-mapping
    return out


def profile_mapping(rows) -> pd.DataFrame:
    from ingrediwise.agents.profile_agent import Onboarding
    res = []
    for r in rows:
        ob = Onboarding()
        try:
            reply = ob.send(r["text"] + " Please set this up from what I said and skip optional questions.")
        except Exception as e:
            res.append({"text": r["text"][:50], "error": str(e)[:80]})
            continue
        p = ob.profile
        got = set(p.allergies) | set(p.sensitivities) | set(p.conditions) | set(p.looking_for)
        want = {t for k in ["allergies", "sensitivities", "conditions", "looking_for"] for t in r["gold"].get(k, [])}
        tp = len(got & want)
        res.append({"text": r["text"][:50], "precision%": pct(tp, len(got)), "recall%": pct(tp, len(want)),
                    "asked_clarifying": "?" in reply, "got": sorted(got), "rejected": ob.rejected})
    return pd.DataFrame(res)


def baseline(cases, profiles, use_photos: bool) -> pd.DataFrame:
    """One vision-LLM call judging label + profile, no tools/KB/rules."""
    from typing import Literal

    from langchain_core.messages import HumanMessage
    from pydantic import BaseModel

    from ingrediwise import llm
    from ingrediwise.agents.extraction_agent import _data_uri
    from ingrediwise.tools.normalize import normalize

    class F(BaseModel):
        ingredient: str
        level: Literal["confirmed", "caution", "uncertain"]

    class Out(BaseModel):
        flags: list[F]

    rows = []
    for c in cases:
        for pname, gold in c["gold_flags"].items():
            if pname not in profiles:
                continue
            prof = profiles[pname]
            ask = ("List the ingredients in this product that matter for this user's profile, with level confirmed "
                   "(contains an allergen), caution (sensitivity/irritant or severe-allergy cross-contact) or uncertain. "
                   f"Profile: {prof.model_dump_json(exclude={'confirmed_by_user', 'unmapped', 'diet_goals'})}")
            photo = DATA / c["image"] if use_photos and c.get("image") else None
            if photo and photo.exists():
                msg = HumanMessage(content=[{"type": "text", "text": ask},
                                            {"type": "image_url", "image_url": {"url": _data_uri(photo.read_bytes())}}])
                kind = "vision"
            else:
                msg = HumanMessage(content=ask + "\nLabel: " + c["label_text"])
                kind = "text"
            log, t = [], time.perf_counter()
            try:
                out = llm.structured(llm.get_vision_llm() if kind == "vision" else llm.get_text_llm(), Out, [msg], log,
                                     "baseline", kind=kind)
            except Exception as e:
                rows.append({"case": c["id"], "profile": pname, "error": str(e)[:100]})
                continue
            p = {}
            for f in out.flags:
                for x in normalize(f.ingredient):
                    if x.canonical_id and LEVEL_RANK[f.level] > LEVEL_RANK.get(p.get(x.canonical_id, ""), 0):
                        p[x.canonical_id] = f.level
            g = {x["id"]: x["level"] for x in gold}
            tp = [i for i in g if i in p]
            rows.append({"config": "baseline (1 LLM call)", "case": c["id"], "profile": pname, "category": c["category"],
                         "routed": c["category"], "routing_ok": True, "gold": len(g), "tp": len(tp),
                         "fn": len(g) - len(tp), "fp": len([i for i in p if i not in g]),
                         "allergen_gold": sum(is_allergen(i) for i in g), "allergen_tp": sum(is_allergen(i) for i in tp),
                         "level_ok": sum(g[i] == p[i] for i in tp), "unknown_flags": 0, "norm_gold": 0, "norm_ok": 0,
                         "halluc_fail": 0, "llm_calls": 1, "tokens": log[0].input_tokens + log[0].output_tokens,
                         "latency_ms": round((time.perf_counter() - t) * 1000), "missed": "", "false_alarms": ""})
    return pd.DataFrame(rows)


ABLATION = [
    ("exact", {"use_fuzzy": False, "llm_pick": False, "resolver": False, "verifier": False, "agents": False}),
    ("+fuzzy", {"use_fuzzy": True, "llm_pick": False, "resolver": False, "verifier": False, "agents": False}),
    ("+LLM pick", {"use_fuzzy": True, "llm_pick": True, "resolver": False, "verifier": False, "agents": False}),
    ("+resolver", {"use_fuzzy": True, "llm_pick": True, "resolver": True, "verifier": False, "agents": False}),
    ("+verifier (full agents)", {"use_fuzzy": True, "llm_pick": True, "resolver": True, "verifier": True, "agents": True}),
]


def show(title: str, df: pd.DataFrame) -> None:
    print(f"\n== {title} " + "=" * max(0, 70 - len(title)))
    print(df.to_string(index=False) if len(df) else "(no rows)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--mode", choices=["backup", "agents"], default="backup")
    ap.add_argument("--photos", action="store_true", help="run from the rendered label photos (extraction)")
    ap.add_argument("--baseline", action="store_true", help="one vision-LLM call per case (needs an LLM)")
    ap.add_argument("--ablation", action="store_true", help="exact -> +fuzzy -> +LLM pick -> +resolver -> +verifier")
    ap.add_argument("--profile-mapping", action="store_true", help="profile agent on free-text descriptions")
    ap.add_argument("--no-synthetic", action="store_true")
    args = ap.parse_args(argv)

    RESULTS.mkdir(exist_ok=True)
    cases, profiles = load(args.split), demo_profiles()
    tag = f"{args.split}_{args.mode}{'_photos' if args.photos else ''}"
    uses_llm = args.mode == "agents" or args.baseline or args.ablation or args.profile_mapping
    if uses_llm and config.LLM_PROVIDER != "ollama":   # keep each provider's CSVs apart
        tag += f"_{config.LLM_PROVIDER}"
    print(f"IngrediWise eval: split={args.split} mode={args.mode} cases={len(cases)} "
          f"photos={'yes' if args.photos else 'no'}")

    df = run_cases(cases, args.mode, profiles, use_photos=args.photos, label=args.mode)
    df.to_csv(RESULTS / f"{tag}_cases.csv", index=False)
    if "error" in df and df["error"].notna().any():
        show("errors", df[df["error"].notna()][["case", "profile", "error"]])
    summ = summarize(df)
    summ.to_csv(RESULTS / f"{tag}_summary.csv", index=False)
    show("per-category metrics", summ)
    show("first failing stage (missed flags)", stage_table(df))
    bad = df[(df.fn > 0) | (df.fp > 0) | (df.level_diff.fillna("") != "")] if "fn" in df else df
    if len(bad):
        show("cases with misses / false alarms / level differences",
             bad[["case", "profile", "missed", "false_alarms", "level_diff"]])

    if not args.no_synthetic:
        syn = synthetic_tables(args.mode, profiles)
        prof_rows = syn.pop("_profile_rows", [])
        for name, t in syn.items():
            show(f"synthetic: {name}", t)
            t.to_csv(RESULTS / f"{tag}_syn_{name.split()[0]}.csv", index=False)
        if args.profile_mapping and prof_rows:
            pm = profile_mapping(prof_rows)
            show("profile mapping (profile agent)", pm)
            pm.to_csv(RESULTS / f"{tag}_profile_mapping.csv", index=False)

    if args.baseline:
        b = baseline(cases, profiles, args.photos)
        b.to_csv(RESULTS / f"{tag}_baseline.csv", index=False)
        if "tp" in b:
            show("baseline: one LLM call judging label + profile", summarize(b.dropna(subset=["tp"])))
    if args.ablation:
        parts = []
        for name, opts in ABLATION:
            print(f"  ablation: {name} ...", flush=True)
            parts.append(summarize(run_cases(cases, "agents", profiles, options=opts, label=name)).query("category == 'ALL'")
                         .assign(config=name))
        ab = pd.concat(parts)[["config", "allergen_recall%", "flag_recall%", "flag_precision%", "level_acc%", "norm_acc%",
                               "routing%", "llm_calls", "tokens", "p50_ms", "p95_ms"]]
        ab.to_csv(RESULTS / f"{tag}_ablation.csv", index=False)
        show("ablation", ab)
    print(f"\nCSV files written to {RESULTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
