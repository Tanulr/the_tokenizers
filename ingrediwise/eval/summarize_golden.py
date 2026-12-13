"""Build descriptive benchmark metrics and an evidence-based mismatch ledger."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path

from ingrediwise.eval.benchmark_golden import DEFAULT_OUT, save

LABELS = ["Contains", "Uncertain", "No listed match"]


def evidence(r):
    if not r:
        return ""
    if r.get("status") == "error":
        return r.get("error", "Runtime error")
    flags = r.get("result", {}).get("report", {}).get("flags", [])
    selected = [f for f in flags if f["ingredient"].get("canonical_id")] or flags
    return "; ".join(f"{f['ingredient']['raw']} => {f['ingredient'].get('canonical_id') or 'unknown'} ({f['level']}, trace={f['ingredient']['is_trace']})" for f in selected[:4])[:1000]


def tool_cause(c, r, arm, text):
    if not r:
        return "Not run"
    if r.get("prediction") == c["expected"]:
        return ""
    if r.get("status") == "error":
        if "quota" in r.get("error", "").lower() or "429" in r.get("error", ""):
            return "Provider rate limit prevented a completed result. No label prediction returned."
        if "ingredient list" in r.get("error", "").lower():
            return "OCR/ingredient-section extraction failed. The application returned an error, counted incorrect."
        return "Application/provider runtime error: " + r.get("error_type", "extraction error")
    flags = r["result"]["report"]["flags"]
    unknowns = r["result"]["report"]["unknowns"]
    if c["product_id"] == "G023":
        return "Gold-review candidate: source photo lists peanuts/crustacean cross-contact, no tree nuts. Supplied Contains answer retained. Tool uncertainty also comes from unresolved ingredients."
    if r["prediction"] == "Contains" and c["expected"] == "Uncertain":
        if arm == "local_text" and c["product_id"] == "G019":
            return "Statement-boundary parser: the Contains section consumes the following | May contain section up to a full stop. Tree nut(nut oil) is then added as a direct Contains ingredient."
        return "Cross-contact declaration becomes a non-trace ingredient during extraction/parsing, producing a confirmed tree-nut flag."
    if arm == "local_text" and c["case_id"] == "B002:Tree nuts":
        return "Missing normalization alias: phytosteryl macadamiate remains unknown, so the macadamia derivative receives no confirmed match."
    if arm == "local_photo" and c["expected"] == "Contains" and text.get("prediction") == "Contains":
        return "Photo extraction/section parsing failed to produce the target match found by the same rules on the supplied transcription."
    if r["prediction"] == "Uncertain" and c["expected"] == "No listed match":
        weak = sorted({f["ingredient"].get("canonical_id") for f in flags if f["ingredient"].get("canonical_id") and f["ingredient"].get("evidence") in {"weak", "contested"}})
        reasons = []
        if weak:
            reasons.append("Policy mismatch: disputed tree-nut classification of " + ", ".join(weak))
        if unknowns:
            reasons.append("Unknown ingredient(s) trigger blanket profile uncertainty")
        if arm == "local_photo" and text.get("prediction") == c["expected"]:
            reasons.append("OCR introduces unknown/non-ingredient text absent from the supplied transcription")
        return ". ".join(reasons) + "." if reasons else "Uncertainty flag disagrees with the supplied label-presence answer."
    if c["expected"] == "Contains" and r["prediction"] != "Contains":
        return "No confirmed/caution target match survived extraction, normalization and verification. Inspect unresolved target aliases and any AI-resolved matches capped at uncertain."
    if r["prediction"] == "Contains" and c["expected"] == "No listed match":
        return "Tool produced a non-trace target flag inconsistent with gold. Inspect its resolved canonical ID, source text and verifier additions."
    return "Tool label category differs from gold; flags and extracted text are retained for inspection."


def chat_cause(c, arm):
    if c[arm] == c["expected"]:
        return ""
    pid = c["product_id"]
    if pid == "G023":
        return "Gold-review candidate: no tree nuts visible in supplied label; peanuts are a separate declared cross-contact item. Gold retained."
    if arm == "gpt":
        if pid == "G019":
            return "Inferred: May contain tree nut declaration appears treated as confirmed ingredient presence."
        if pid in {"G016", "B005", "B023"}:
            return "Inferred: coconut/coconut-derived ingredients appear classified as tree nuts, inconsistent with this golden dataset's policy."
        if pid in {"B008", "B012"}:
            return "Inferred: shea butter appears classified as a tree nut, inconsistent with this golden dataset's policy."
        if pid == "B029":
            return "Inferred: broad botanical-oil classification (argan, coconut or apricot kernel); no listed target tree nut in supplied transcription."
    if arm == "claude":
        if pid == "B002":
            return "Inferred: macadamia-derived phytosteryl macadamiate was missed."
        if pid == "B005":
            return "Inferred: abstention for truncated ingredient text or coconut derivatives; gold uses No listed match."
        if pid in {"B008", "B012"}:
            return "Inferred: uncertainty about shea classification; gold uses No listed match."
        if pid == "B027":
            return "Inferred: caution about incomplete text or botanical origins; the chat rationale was not supplied."
    return "Cause unconfirmed: original chat rationale and prompt are not included in the workbook."


def evidence_review(c, r):
    if not r or c["expected"] != "Uncertain" or r.get("prediction") != "Uncertain":
        return ""
    flags = r.get("result", {}).get("report", {}).get("flags", [])
    if any(f["ingredient"]["is_trace"] and any(t.startswith("tree_nut") for t in f["ingredient"]["tags"]) for f in flags):
        return ""
    unknown_traces = [f["ingredient"]["raw"] for f in flags if f["ingredient"]["is_trace"] and not f["ingredient"].get("canonical_id")]
    return "Category agrees, but no canonical tree-nut trace flag. " + ("Unresolved trace: " + ", ".join(unknown_traces[:3]) if unknown_traces else "Uncertainty comes from other flags.")


def metrics(cases, predictions):
    available = [(c, predictions[c["case_id"]]) for c in cases if c["case_id"] in predictions]
    n = len(available)
    correct = sum(c["expected"] == p for c, p in available)
    conf = {gold: {pred: sum(c["expected"] == gold and p == pred for c, p in available)
                   for pred in LABELS + ["Error"]} for gold in LABELS}
    f1 = []
    recalls = {}
    for label in LABELS:
        tp = conf[label][label]
        fp = sum(c["expected"] != label and p == label for c, p in available)
        fn = sum(c["expected"] == label and p != label for c, p in available)
        f1.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
        recalls[label] = tp/(tp+fn) if tp+fn else None
    return dict(checks=n, correct=correct, accuracy=correct/n if n else None, macro_f1=sum(f1)/len(f1),
                recalls=recalls, confusion=conf, predictions=dict(Counter(p for _, p in available)))


def total_estimate(records):
    """An unrun/unpriced model has no total estimate; it is not a free API run."""
    values = [record.get("api_cost_usd") for record in records]
    return sum(values) if values and all(value is not None for value in values) else None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--report", type=Path, help="Default: report.json inside --out")
    args = ap.parse_args()
    frozen = json.loads((args.out / "frozen.json").read_text(encoding="utf-8"))
    cases = frozen["cases"]
    runs = {}
    for arm in ["local_text", "local_photo", "gemini_photo"]:
        p = args.out / (arm + ".json")
        runs[arm] = {r["case_id"]:r for r in json.loads(p.read_text(encoding="utf-8"))} if p.exists() else {}
    preds = {arm: {c["case_id"]:c[arm] for c in cases} for arm in ["gpt","claude"]}
    preds.update({arm:{k:r["prediction"] for k,r in rs.items()} for arm,rs in runs.items()})
    rows, mistakes = [], []
    for c in cases:
        row = dict(c)
        row["gold_review"] = "Review Contains: supplied image shows peanuts/crustacean cross-contact, no tree nuts. Original label unchanged." if c["product_id"] == "G023" else ""
        row["results"] = {arm:runs[arm].get(c["case_id"]) for arm in runs}
        row["evidence_reviews"] = {arm:evidence_review(c,rs.get(c["case_id"])) for arm,rs in runs.items()}
        row["causes"] = {arm:chat_cause(c,arm) for arm in ["gpt","claude"]}
        row["causes"].update({arm:tool_cause(c, rs.get(c["case_id"]), arm, runs["local_text"].get(c["case_id"],{})) for arm, rs in runs.items()})
        for arm, pp in preds.items():
            prediction = pp.get(c["case_id"])
            if prediction is not None and prediction != c["expected"]:
                record = runs.get(arm,{}).get(c["case_id"])
                mistakes.append(dict(arm=arm, case_id=c["case_id"], sheet=c["sheet"], row=c["row"],
                                     product_id=c["product_id"], check=c["check"], expected=c["expected"], prediction=prediction,
                                     cause=row["causes"][arm], cause_basis="Inferred from labels; chat rationale unavailable" if arm in {"gpt","claude"} and c["product_id"]!="G023" else "Observed source photo or application trace",
                                     evidence=evidence(record) if record else (c["ingredients"] + " " + c["declarations"])[:1000],
                                     image=c["image"], source_product_url=c["source_product_url"]))
        rows.append(row)
    summary = {arm: metrics(cases,p) for arm,p in preds.items()}
    groups = {}
    for group,subset in [("Food tree nuts",[c for c in cases if c["sheet"]=="Food"]),
                         ("Skincare tree nuts",[c for c in cases if c["sheet"]=="Skincare" and c["check"]=="Tree nuts"]),
                         ("Skincare fragrance",[c for c in cases if c["check"]=="Fragrance"])]:
        groups[group] = {arm:metrics(subset,p) for arm,p in preds.items()}
    preflights = []
    for filename in ["gemini_preflight.json","gemini_rate_limit_preflight.json"]:
        p = args.out / filename
        if p.exists():
            preflights.extend(json.loads(p.read_text(encoding="utf-8")))
    result = dict(rows=rows, mistakes=mistakes, summary=summary, groups=groups,
                  protocol=frozen["protocol"], workbook_sha256=frozen["workbook_sha256"],
                  preflights=preflights, source_workbook=frozen["workbook"],
                  cost=dict(local_api_usd=0, gemini_paid_rate_estimate_usd=total_estimate(runs["gemini_photo"].values()),
                            gemini_known_token_estimate_usd=sum(r.get("api_cost_usd") or 0 for r in runs["gemini_photo"].values()),
                            unpriced_scans=sum(r.get("api_cost_usd") is None for r in runs["gemini_photo"].values()),
                            gemini_model_invocations=sum(r.get("api_calls",0) for r in runs["gemini_photo"].values()),
                            gemini_input_tokens=sum(r.get("input_tokens",0) for r in runs["gemini_photo"].values()),
                            gemini_output_tokens=sum(r.get("output_tokens",0) for r in runs["gemini_photo"].values()),
                            preflight_paid_rate_estimate_usd=sum(r.get("api_cost_usd") or 0 for r in preflights),
                            missing_usage_scans=sum(not r.get("usage_complete",False) for r in runs["gemini_photo"].values())))
    save(args.report or args.out / "report.json",result)
    print(json.dumps(dict(summary={a:{k:v for k,v in m.items() if k in {'checks','correct','accuracy','macro_f1'}} for a,m in summary.items()},cost=result['cost']),indent=2))


if __name__ == "__main__":
    main()
