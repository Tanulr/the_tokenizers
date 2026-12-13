"""Run the frozen image benchmark through the unchanged Gemini agent graph.

Loads only GOOGLE_API_KEY/GEMINI_API_KEY from the ignored .env.benchmark file.
Resumes completed cases without rerunning or selecting the best outcome.
Callbacks count model invocations, including calls inside ReAct/structured output.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import importlib
import json
import os
from pathlib import Path
import threading
import time

from ingrediwise.eval.benchmark_golden import REPO, DEFAULT_OUT, digest, get_profile, prediction, save


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--interval", type=float, default=5.0, help="Minimum seconds between observed model invocations (free-tier pacing)")
    args = ap.parse_args()
    keyfile = REPO / ".env.benchmark"
    if keyfile.exists():
        for line in keyfile.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in {"GOOGLE_API_KEY", "GEMINI_API_KEY"}:
                os.environ[key.strip()] = value.strip().strip('"').strip("'")
    if not (os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")):
        raise SystemExit("No local Gemini key available")
    os.environ["LLM_PROVIDER"] = "gemini"
    os.environ["IW_TRUST_UNVERIFIED"] = "1"
    from ingrediwise import config, llm, graph
    importlib.reload(config)
    from langchain_core.callbacks import BaseCallbackHandler
    next_request = [0.0]
    pacing_lock = threading.Lock()

    class Usage(BaseCallbackHandler):
        def __init__(self):
            self.records = {}
            self.lock = threading.Lock()

        def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
            with pacing_lock:
                delay = next_request[0] - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                next_request[0] = time.monotonic() + args.interval
            params = kwargs.get("invocation_params") or {}
            model = params.get("model") or params.get("model_name") or config.GEMINI_TEXT_MODEL
            with self.lock:
                self.records[str(run_id)] = dict(model=model, status="started", started=time.perf_counter(),
                                                started_utc=datetime.now(timezone.utc).isoformat())

        def on_llm_end(self, response, *, run_id, **kwargs):
            with self.lock:
                rec = self.records.setdefault(str(run_id), {})
                usage = {}
                metadata = {}
                for group in response.generations:
                    for generation in group:
                        msg = getattr(generation, "message", None)
                        if msg is not None:
                            usage = getattr(msg, "usage_metadata", None) or usage
                            metadata = getattr(msg, "response_metadata", None) or metadata
                rec.update(status="ok", usage=usage, response_model=metadata.get("model_name"),
                           latency_ms=(time.perf_counter()-rec.get("started",time.perf_counter()))*1000)

        def on_llm_error(self, error, *, run_id, **kwargs):
            with self.lock:
                rec = self.records.setdefault(str(run_id), {})
                rec.update(status="error", error_type=type(error).__name__,
                           latency_ms=(time.perf_counter()-rec.get("started",time.perf_counter()))*1000)

    frozen = json.loads((args.out / "frozen.json").read_text(encoding="utf-8"))
    revision_path = args.out / "gemini_revision.json"
    revision = json.loads(revision_path.read_text(encoding="utf-8")) if revision_path.exists() else {}
    for rel, sha in frozen["code_sha256"].items():
        allowed = revision.get("code_sha256", {}).get(rel, sha)
        if digest(REPO / rel) != allowed:
            raise ValueError(f"Frozen application changed: {rel}")
    original_make = llm._make
    active = Usage()
    def observed_make(kind):
        model = original_make(kind)
        model.callbacks = [*(model.callbacks or []), active]
        return model
    llm._make = observed_make
    save(args.out / "gemini_protocol.json", dict(model_text=config.GEMINI_TEXT_MODEL,
          model_vision=config.GEMINI_VISION_MODEL, profile_scope="Same pure tree-nut or fragrance profile as local",
          inputs="Listed photo only, product name/category/profile. No workbook ingredient transcription or expected answers.",
          settings=f"Gemini compatibility revision recorded separately; unchanged ingredient KB/rules and analysis prompts; IW_TRUST_UNVERIFIED=1; photo_only=True; original SDK retries/timeouts; minimum {args.interval}s between observed invocations",
          counting="Observed LangChain model invocations, not node log count; SDK HTTP retries not separately visible",
          pricing_source="https://ai.google.dev/gemini-api/docs/pricing", pricing_checked="2026-12-12",
          cost_basis="Paid-tier standard token estimate, not invoice; actual free-tier charge may be zero. Unknown-usage failed calls excluded and flagged.",
          model_rates_per_million_usd={"gemini-3.5-flash-lite": {"input":0.30,"output":2.50,"cached_input":0.03}}))
    done_path = args.out / "gemini_photo.json"
    records = json.loads(done_path.read_text(encoding="utf-8")) if done_path.exists() else []
    done = {r["case_id"] for r in records}
    count = 0
    for c in frozen["cases"]:
        if (args.out / "STOP").exists():
            print("Stop requested; completed checks retained.", flush=True)
            break
        if c["case_id"] in done:
            continue
        if args.limit is not None and count >= args.limit:
            break
        active = Usage()
        t = time.perf_counter()
        rec = dict(case_id=c["case_id"], arm="gemini_photo", started_utc=datetime.now(timezone.utc).isoformat())
        try:
            image = REPO / c["image"]
            if digest(image) != c["image_sha256"]:
                raise ValueError("Frozen image hash changed")
            res = graph.run(get_profile(c["check"]), image=image.read_bytes(), category=c["category"],
                            name=c["name"], profile_name=c["check"], photo_only=True)
            rec.update(status="ok", prediction=prediction(res), result=res.model_dump())
        except Exception as exc:
            message = str(exc)
            for key in (os.environ.get("GOOGLE_API_KEY"), os.environ.get("GEMINI_API_KEY")):
                if key:
                    message = message.replace(key,"[REDACTED]")
            rec.update(status="error", prediction="Error", error_type=type(exc).__name__, error=message[:800])
        calls = list(active.records.values())
        for call in calls:
            call.pop("started", None)
        rec.update(wall_ms=(time.perf_counter()-t)*1000, calls=calls, api_calls=len(calls),
                   input_tokens=sum(x.get("usage",{}).get("input_tokens",0) for x in calls),
                   output_tokens=sum(x.get("usage",{}).get("output_tokens",0) for x in calls),
                   usage_complete=all(x.get("status")=="ok" and bool(x.get("usage")) for x in calls) and bool(calls))
        priced = all(str(x.get("model", "")).removeprefix("models/") == "gemini-3.5-flash-lite" for x in calls)
        estimate = 0.0
        for call in calls:
            u = call.get("usage", {})
            cached = (u.get("input_token_details") or {}).get("cache_read",0) or 0
            estimate += ((u.get("input_tokens",0)-cached)*0.30 + cached*0.03 + u.get("output_tokens",0)*2.50)/1_000_000
        rec["api_cost_usd"] = estimate if priced and calls else None
        rec["cost_status"] = "Paid-tier token estimate" if rec["usage_complete"] and priced else "Partial estimate; missing usage" if priced else "Unpriced model"
        records.append(rec)
        save(done_path, records)
        count += 1
        print(f"Gemini {len(records)}/{len(frozen['cases'])} {c['case_id']}: {rec['status']} {rec['prediction']}; calls={len(calls)} tokens={rec['input_tokens']}/{rec['output_tokens']}", flush=True)
        if rec.get("error") and any(code in rec["error"].lower() for code in ("api key not valid","api_key_invalid","permission_denied","resource_exhausted","429","quota")):
            print("Stopped on authentication/quota error; completed cases retained. No remaining case is counted as run.",flush=True)
            break


if __name__ == "__main__":
    main()
