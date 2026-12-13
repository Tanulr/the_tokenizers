"""Freeze the supplied workbook, then evaluate unchanged local photo/text pipelines.

Prepare with Python + openpyxl; run with the project's Python environment.
No expected answer or chat prediction is passed to the application.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import time
from datetime import datetime, timezone

REPO = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO / ".runs" / "golden"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def prepare(workbook, out):
    import openpyxl  # Reader only. Workbook authoring uses artifact-tool.
    wb = openpyxl.load_workbook(workbook, data_only=False)
    cases = []
    root = REPO / "datasets" / "final_dataset"
    for sheet in wb:
        for row in range(2, sheet.max_row + 1):
            vals = [sheet.cell(row, col).value for col in range(1, 10)]
            if not vals[0]:
                continue
            pid, category, filename, check, ingredients, declarations, expected, gpt, claude = vals
            parent = root / ("food" if category == "Food" else "body_care")
            folders = list(parent.glob(pid + "_*"))
            if len(folders) != 1:
                raise ValueError(f"{pid}: expected exactly one product folder")
            image = folders[0] / filename
            if not image.is_file():
                raise FileNotFoundError(image)
            meta = json.loads((folders[0] / "metadata.json").read_text(encoding="utf-8"))
            if check not in {"Tree nuts", "Fragrance"}:
                raise ValueError(check)
            cases.append(dict(case_id=f"{pid}:{check}", sheet=sheet.title, row=row,
                              product_id=pid, category="food" if category == "Food" else "cosmetic",
                              check=check, name=meta["product_name"],
                              source_product_url=meta["source_product_url"],
                              image=str(image.relative_to(REPO)), image_sha256=digest(image),
                              ingredients=ingredients or "", declarations=declarations or "",
                              expected=expected, gpt=gpt, claude=claude))
    if len({c["case_id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate product/check pairs")
    paths = sorted((REPO / "ingrediwise").rglob("*.py"))
    paths += sorted((REPO / "ingrediwise" / "kb").glob("*.json"))
    frozen = dict(created_utc=datetime.now(timezone.utc).isoformat(), workbook=str(Path(workbook).resolve()),
                  workbook_sha256=digest(workbook), cases=cases,
                  code_sha256={str(p.relative_to(REPO)): digest(p) for p in paths},
                  protocol=dict(trust_unverified=True, photo_only=True, fuzzy_matching=True,
                                nut_profile="tree_nut:all", fragrance_profile="fragrance only; no eczema condition",
                                prediction_mapping="Non-trace confirmed or caution flag => Contains; otherwise any flag => Uncertain; otherwise No listed match. Runtime errors => Error, scored incorrect.",
                                local_photo_extraction="One unmodified OCR extraction per distinct photo, reused across checks for that product. Each check re-runs analyze and finish.",
                                text_input="Workbook Ingredient List plus Ingredient Transcription declarations; no gold or chat output",
                                gold_policy="Frozen supplied labels; suspected discrepancies retained",
                                cost="Local API cost USD 0; hardware/electricity not measured. Chat costs not supplied."))
    target = out / "frozen.json"
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite frozen benchmark: {target}")
    save(target, frozen)
    print(json.dumps(dict(cases=len(cases), products=len({c['product_id'] for c in cases}), output=str(target))))


def get_profile(check):
    from ingrediwise.schemas import Profile
    if check == "Tree nuts":
        return Profile(allergies=["tree_nut:all"], confirmed_by_user=True)
    return Profile(sensitivities=["fragrance"], confirmed_by_user=True)


def prediction(result):
    flags = result.report.flags
    if any(f.level in {"confirmed", "caution"} and not f.ingredient.is_trace for f in flags):
        return "Contains"
    return "Uncertain" if flags else "No listed match"


def run_local(out, workers):
    os.environ["IW_TRUST_UNVERIFIED"] = "1"
    from ingrediwise import config
    import importlib
    importlib.reload(config)
    from ingrediwise import backup_pipeline as pipeline
    from ingrediwise.schemas import ProductMeta
    frozen = json.loads((out / "frozen.json").read_text(encoding="utf-8"))
    for rel, sha in frozen["code_sha256"].items():
        if digest(REPO / rel) != sha:
            raise ValueError(f"Frozen application changed: {rel}")
    cases = frozen["cases"]
    start = time.perf_counter()
    records = []
    for c in cases:
        t = time.perf_counter()
        try:
            text = c["ingredients"] + ("\n" + c["declarations"] if c["declarations"] else "")
            res = pipeline.run(get_profile(c["check"]), text=text, name=c["name"], category=c["category"], profile_name=c["check"])
            record = dict(case_id=c["case_id"], arm="local_text", status="ok", prediction=prediction(res),
                          wall_ms=(time.perf_counter()-t)*1000, api_cost_usd=0, api_calls=0, result=res.model_dump())
        except Exception as exc:
            record = dict(case_id=c["case_id"], arm="local_text", status="error", prediction="Error", error=str(exc),
                          wall_ms=(time.perf_counter()-t)*1000, api_cost_usd=0, api_calls=0)
        records.append(record)
    save(out / "local_text.json", records)
    print(f"Text: {len(records)} checks complete", flush=True)

    unique = {c["image"]: c for c in cases}
    def extract(c):
        path = REPO / c["image"]
        if digest(path) != c["image_sha256"]:
            raise ValueError(f"Frozen image changed: {path}")
        target = out / "ocr" / (c["product_id"] + ".json")
        if target.exists():
            cached = json.loads(target.read_text(encoding="utf-8"))
            if cached["image_sha256"] == c["image_sha256"]:
                return cached
            raise ValueError("OCR cache image hash mismatch")
        t = time.perf_counter()
        log = []
        rec = dict(image=c["image"], image_sha256=c["image_sha256"])
        try:
            product = pipeline.product_from_photo(path.read_bytes(), log, c["category"], photo_only=True)
            product.name = c["name"]
            rec.update(status="ok", product=product.model_dump())
        except Exception as exc:
            rec.update(status="error", error=str(exc))
        rec.update(wall_ms=(time.perf_counter()-t)*1000, log=[e.model_dump() for e in log])
        save(target, rec)
        return rec
    extracted = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(extract, c): c for c in unique.values()}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            c = futures[fut]
            extracted[c["image"]] = fut.result()
            print(f"OCR {i}/{len(unique)} {c['product_id']}: {extracted[c['image']]['status']}", flush=True)
    photo_records = []
    for c in cases:
        ex = extracted[c["image"]]
        t = time.perf_counter()
        rec = dict(case_id=c["case_id"], arm="local_photo", api_cost_usd=0, api_calls=0,
                   extraction_ms=ex["wall_ms"], shared_extraction=len([x for x in cases if x["image"] == c["image"]]) > 1)
        try:
            if ex["status"] != "ok":
                raise RuntimeError(ex["error"])
            p = ProductMeta.model_validate(ex["product"])
            logs = []
            resolved, report, category = pipeline.analyze(p, get_profile(c["check"]), logs)
            res = pipeline.finish(p, get_profile(c["check"]), c["check"], resolved, report, category, logs)
            rec.update(status="ok", prediction=prediction(res), result=res.model_dump())
        except Exception as exc:
            rec.update(status="error", prediction="Error", error=str(exc))
        rec["analysis_ms"] = (time.perf_counter()-t)*1000
        rec["wall_ms"] = ex["wall_ms"] + rec["analysis_ms"]
        photo_records.append(rec)
    save(out / "local_photo.json", photo_records)
    save(out / "local_run.json", dict(completed_utc=datetime.now(timezone.utc).isoformat(),
                                      total_wall_ms=(time.perf_counter()-start)*1000, workers=workers,
                                      distinct_extractions=len(unique), checks=len(cases), api_cost_usd=0))
    for label, rs in [("text",records),("photo",photo_records)]:
        expected = {c["case_id"]: c["expected"] for c in cases}
        print(label, sum(r["prediction"] == expected[r["case_id"]] for r in rs), "/", len(rs), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["prepare", "local"])
    p.add_argument("--workbook", type=Path, default=REPO.parent / "Golden Dataset.xlsx")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--workers", type=int, default=2)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.action == "prepare":
        prepare(args.workbook, args.out)
    else:
        run_local(args.out, args.workers)


if __name__ == "__main__":
    main()
