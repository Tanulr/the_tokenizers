"""LangGraph wiring for MODE=agents.

    route -> [lookup] -> [extraction] -> prepare (parse/normalize/rules; coordinator LLM only if
    the category is ambiguous) -> analysis (food|skin agent) -> [resolver -> analysis] ->
    explanation -> verifier -> [explanation (one rewrite) -> verifier] -> finalize

Flags come only from match_profile (+ validated uncertain verifier flags); finalize enforces
safety invariants 1-5 in code regardless of what any agent returned.
"""
from __future__ import annotations

import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from ingrediwise import config, llm
from ingrediwise.backup_pipeline import InputError, analyze, banners, product_from_barcode, product_from_text
from ingrediwise.schemas import (AnalysisReport, Explanation, Flag, LogEntry, ProductMeta, Profile, ResolvedIngredient,
                                 ScanResult, VerificationReport)
from ingrediwise.tools.checks import check_explanation, enforce_flags, superset_issues
from ingrediwise.tools.explain import template_explanation

DEFAULT_OPTIONS = {"use_fuzzy": True, "llm_pick": True, "resolver": True, "verifier": True, "agents": True}


class State(TypedDict, total=False):
    photo_only: bool
    input_name: str | None
    profile: Profile
    profile_name: str
    barcode: str | None
    image: bytes | None
    category: str
    raw_text: str | None
    product: ProductMeta | None
    product_meta: dict
    raw_ingredients: list[str]
    traces: list[str]
    resolved: list[ResolvedIngredient]
    rules_flags: list[Flag]
    report: AnalysisReport
    explanation: Explanation | None
    verification: VerificationReport | None
    rewrite_count: int
    resolver_done: bool
    resolver_changed: int
    analysis_kind: str
    options: dict
    error: str | None
    log: list[LogEntry]


def _route_log(state: State, detail: str) -> None:
    state["log"].append(LogEntry(node="coordinator", detail=detail))


# ---------------------------------------------------------------- nodes
def route(state: State) -> State:
    return state


def route_next(state: State) -> str:
    if state.get("barcode"):
        _route_log(state, "deterministic: barcode -> lookup")
        return "lookup"
    if state.get("image") is not None:
        _route_log(state, "deterministic: photo -> extraction")
        return "extraction"
    _route_log(state, "deterministic: pasted text -> prepare")
    return "prepare"


def lookup(state: State) -> State:
    state["product"] = product_from_barcode(state["barcode"], state["log"])
    if state.get("category", "unknown") != "unknown":
        state["product"].category = state["category"]
    return state


def after_lookup(state: State) -> str:
    p = state["product"]
    if p.ingredients_text.strip():
        return "prepare"
    if state.get("image") is not None:
        _route_log(state, "deterministic: lookup found no ingredients -> extraction")
        return "extraction"
    state["error"] = " ".join(p.warnings) or "No ingredients found; take a photo of the label."
    return END


def extraction(state: State) -> State:
    log, image = state["log"], state["image"]
    if not state.get("barcode") and not state.get("photo_only"):
        try:
            from ingrediwise.tools.barcode import decode_barcode
            code = decode_barcode(image)
        except RuntimeError:
            code = None
        if code:
            p = product_from_barcode(code, log)
            if p.ingredients_text.strip():
                state["product"] = p
                return state
    known = state.get("product")
    try:
        from ingrediwise.agents.extraction_agent import extract_label
        label = extract_label(image, log)
        source = "photo-llm"
    except Exception as e:  # model missing/failed -> local OCR fallback
        log.append(LogEntry(node="extraction", detail=f"vision LLM failed ({e.__class__.__name__}); using local OCR"))
        from ingrediwise.tools.extract import ExtractionError, extract_with_ocr
        try:
            label, _, warns = extract_with_ocr(image)
        except ExtractionError as e2:
            state["error"] = str(e2)
            return state
        source = "photo-ocr"
    if len(label.ingredients) < 2:
        state["error"] = "No ingredient list found in the photo. Try a sharper close-up, or paste the text."
        return state
    state["raw_ingredients"], state["traces"] = label.ingredients, label.traces
    state["product"] = ProductMeta(
        source=source, category=state.get("category", "unknown"), name=state.get('input_name') or (known.name if known else "") or "Label photo",
        brand=known.brand if known else "", barcode=state.get("barcode"),
        ingredients_text=", ".join(label.ingredients), traces_text=", ".join(label.traces),
        extraction_confidence=label.confidence,
        warnings=(warns if source == 'photo-ocr' else ([] if label.confidence >= 0.7 else [f"Extraction confidence is low ({label.confidence:.0%})."])))
    return state


def after_extraction(state: State) -> str:
    return END if state.get("error") else "prepare"


def prepare(state: State) -> State:
    if state.get("product") is None:
        state["product"] = product_from_text(state.get("raw_text") or "", state.get("category", "unknown"))
    p, opts = state["product"], state["options"]
    resolved, report, category = analyze(p, state["profile"], state["log"], use_fuzzy=opts["use_fuzzy"])
    if category == "unknown" and opts["agents"]:
        try:
            from ingrediwise.agents.coordinator import choose_analysis_agent
            r = choose_analysis_agent(p.name, p.ingredients_text, state["log"])
            category = "food" if r.analysis_agent == "food" else "cosmetic"
            _route_log(state, f"llm: ambiguous category -> {r.analysis_agent} ({r.reason[:80]})")
        except Exception as e:
            _route_log(state, f"llm routing failed ({e.__class__.__name__}); applying all rules")
    elif category != "unknown":
        _route_log(state, f"deterministic: category {category}")
    p.category = category if p.category == "unknown" else p.category
    resolved, report, category = analyze(p, state["profile"], state["log"], resolved=resolved)
    state.update(resolved=resolved, report=report, rules_flags=report.flags,
                 analysis_kind="food" if category == "food" else "skin")
    return state


def analysis(state: State) -> State:
    if not state["options"]["agents"]:
        return state
    p, rep = state["product"], state["report"]
    try:
        from ingrediwise.agents.analysis import run_analysis
        out = run_analysis(state["analysis_kind"], p.name, p.ingredients_text + (". May contain: " + p.traces_text if p.traces_text else ""),
                           state["profile"], p.category, state["resolved"], rep, state["log"])
        if state["analysis_kind"] == "skin" and out.exposure in {"leave_on", "rinse_off", "eyes", "lips"}:
            rep.exposure = out.exposure
        rep.suspected_hidden_sources = list(dict.fromkeys(rep.suspected_hidden_sources + out.suspected_hidden_sources))[:5]
    except Exception as e:
        state["log"].append(LogEntry(node=f"{state['analysis_kind']}_agent", detail=f"failed: {e.__class__.__name__}: {e}"[:200]))
    return state


def after_analysis(state: State) -> str:
    opts = state["options"]
    unknown = [r for r in state["resolved"] if r.canonical_id is None]
    if unknown and not state.get("resolver_done") and (opts["llm_pick"] or opts["resolver"]):
        _route_log(state, f"deterministic: {len(unknown)} unknown -> resolver")
        return "resolver"
    return "explanation"


def resolver(state: State) -> State:
    from ingrediwise.agents.resolver_agent import MAX_ITEMS, llm_pick, resolve_one
    opts, log = state["options"], state["log"]
    out, changed, n = [], 0, 0
    for r in state["resolved"]:
        if r.canonical_id is None and n < MAX_ITEMS and "[unreadable]" not in r.raw:
            n += 1
            new = llm_pick(r, log) if opts["llm_pick"] else r
            if new.canonical_id is None and opts["resolver"]:
                new = resolve_one(new, log)
            changed += new.canonical_id is not None
            out.append(new)
        else:
            out.append(r)
    state["resolver_done"] = True
    if changed:
        old_hidden = state["report"].suspected_hidden_sources
        _, report, _ = analyze(state["product"], state["profile"], log, resolved=out)
        report.suspected_hidden_sources = old_hidden
        state.update(resolved=out, report=report, rules_flags=report.flags)
    state["resolver_changed"] = changed
    return state


def after_resolver(state: State) -> str:
    return "analysis" if state.get("resolver_changed") else "explanation"


def explanation(state: State) -> State:
    p, rep = state["product"], state["report"]
    issues = None
    if state.get("verification") is not None:          # second pass = the one allowed rewrite
        state["rewrite_count"] = state.get("rewrite_count", 0) + 1
        issues = state["verification"].issues
    if not state["options"]["agents"]:
        state["explanation"] = template_explanation(rep, state["profile"], p.category, web_data=p.web_data,
                                                    source_name=p.url)
        return state
    try:
        from ingrediwise.agents.explanation_agent import write_explanation
        state["explanation"] = write_explanation(rep, state["profile"], p.category, state["log"], issues,
                                                 web_note=p.url if p.web_data else None)
    except Exception as e:
        state["log"].append(LogEntry(node="explanation", detail=f"failed ({e.__class__.__name__}); template used"))
        state["explanation"] = template_explanation(rep, state["profile"], p.category, web_data=p.web_data,
                                                    source_name=p.url)
    return state


def verifier(state: State) -> State:
    from ingrediwise.agents.verifier_agent import verify
    p = state["product"]
    raw = " ".join([p.ingredients_text, p.traces_text])
    t = time.perf_counter()
    v = verify(raw, state["profile"], p.category, state["report"], state["explanation"], state["resolved"],
               state["log"], use_llm=state["options"]["verifier"] and state["options"]["agents"])
    if not (state["options"]["verifier"] and state["options"]["agents"]):
        state["log"].append(LogEntry(node="verifier", detail="deterministic checks only",
                                     latency_ms=(time.perf_counter() - t) * 1000))
    flags, issues = enforce_flags(state["rules_flags"], state["report"].flags + v.added_flags, raw)
    state["report"].flags = flags
    v.issues += issues
    state["verification"] = v
    return state


def after_verifier(state: State) -> str:
    v = state["verification"]
    if v.action == "rewrite" and state.get("rewrite_count", 0) < config.MAX_REWRITES:
        _route_log(state, "verifier requested a rewrite")
        return "explanation"
    return "finalize"


def finalize(state: State) -> State:
    p, rep, v = state["product"], state["report"], state["verification"]
    raw = " ".join([p.ingredients_text, p.traces_text])
    rep.flags, drop_issues = enforce_flags(state["rules_flags"], rep.flags, raw)   # invariants 1, 2
    assert not superset_issues(state["rules_flags"], rep.flags)
    expl = state["explanation"]
    problems = check_explanation(expl, rep.flags, rep.highlights, state["resolved"])
    if v.action == "fallback" or problems:
        state["log"].append(LogEntry(node="finalize", detail=f"template fallback: {problems[:3] or v.action}"))
        expl = template_explanation(rep, state["profile"], p.category, web_data=p.web_data, source_name=p.url)
    else:
        # Verifier-added flags arrive after the text was written: append them deterministically.
        covered = " ".join(expl.per_flag).lower()
        for f in rep.flags:
            if f.origin == "verifier" and f.ingredient.raw.lower() not in covered:
                expl.per_flag.append(f"UNCERTAIN: {f.ingredient.raw}. {f.reason} Source: {f.source_url}")
    # Highlights always after warnings (invariant 5): the schema keeps them in a separate list.
    state["explanation"] = expl
    return state


# ---------------------------------------------------------------- graph
def build_graph():
    g = StateGraph(State)
    for name, fn in [("route", route), ("lookup", lookup), ("extraction", extraction), ("prepare", prepare),
                     ("analysis", analysis), ("resolver", resolver), ("explanation", explanation),
                     ("verifier", verifier), ("finalize", finalize)]:
        g.add_node(name, fn)
    g.set_entry_point("route")
    g.add_conditional_edges("route", route_next, ["lookup", "extraction", "prepare"])
    g.add_conditional_edges("lookup", after_lookup, ["prepare", "extraction", END])
    g.add_conditional_edges("extraction", after_extraction, ["prepare", END])
    g.add_edge("prepare", "analysis")
    g.add_conditional_edges("analysis", after_analysis, ["resolver", "explanation"])
    g.add_conditional_edges("resolver", after_resolver, ["analysis", "explanation"])
    g.add_edge("explanation", "verifier")
    g.add_conditional_edges("verifier", after_verifier, ["explanation", "finalize"])
    g.add_edge("finalize", END)
    return g.compile()


_GRAPH = None


def run(profile: Profile, *, barcode: str | None = None, image: bytes | None = None, text: str | None = None,
        category: str = "unknown", name: str | None = None, profile_name: str = "",
        options: dict[str, Any] | None = None, photo_only: bool = False) -> ScanResult:
    global _GRAPH
    opts = {**DEFAULT_OPTIONS, **(options or {})}
    if opts["agents"]:
        llm.check_available("vision" if image is not None else "text")
    _GRAPH = _GRAPH or build_graph()
    product = product_from_text(text, category, name or "Pasted ingredients") if text else None
    state: State = {"profile": profile, "profile_name": profile_name, "barcode": barcode, "image": image,
                    'photo_only': photo_only, 'input_name': name,
                    "category": category, "raw_text": text, "product": product, "options": opts,
                    "rewrite_count": 0, "log": [], "error": None, "verification": None, "resolver_done": False,
                    "resolver_changed": 0}
    out = _GRAPH.invoke(state, {"recursion_limit": config.GRAPH_RECURSION_LIMIT})
    if out.get("error"):
        raise InputError(out["error"])
    return ScanResult(mode="agents", profile_name=profile_name, product=out["product"], resolved=out["resolved"],
                      rules_flags=out["rules_flags"], report=out["report"], explanation=out["explanation"],
                      verification=out["verification"], banners=banners(out["report"]), log=out["log"])
