"""The only module that imports an LLM provider SDK. Switch with LLM_PROVIDER=gemini|ollama|openai.

Privacy: Gemini's free tier may use inputs to improve Google's products. Send only synthetic
profiles and product labels through it. The same rule applies to OpenAI (paid API).
LLM_PROVIDER=ollama keeps everything on this machine.
"""
from __future__ import annotations

import os
import time
from typing import Any

from ingrediwise import config
from ingrediwise.schemas import LogEntry


class LLMUnavailable(RuntimeError):
    pass


def provider() -> str:
    return config.LLM_PROVIDER


def model_name(kind: str = "text", prov: str | None = None) -> str:
    prov = prov or provider()
    if prov == "gemini":
        return config.GEMINI_VISION_MODEL if kind == "vision" else config.GEMINI_TEXT_MODEL
    if prov == "openai":
        return config.OPENAI_VISION_MODEL if kind == "vision" else config.OPENAI_TEXT_MODEL
    return config.OLLAMA_VISION_MODEL if kind == "vision" else config.OLLAMA_TEXT_MODEL


def _make(kind: str, prov: str | None = None, timeout: float | None = None):
    """`prov` overrides LLM_PROVIDER for one call; `timeout` (seconds) also turns retries off."""
    prov = prov or provider()
    name = model_name(kind, prov)
    if prov == "gemini":
        if not (os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")):
            raise LLMUnavailable("Set GOOGLE_API_KEY (free key from Google AI Studio), or use LLM_PROVIDER=ollama.")
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=name, temperature=0, max_retries=1, timeout=timeout or 60)
    if prov == "ollama":
        from langchain_ollama import ChatOllama
        # reasoning=False turns off qwen3's thinking mode: much faster, and enough for these tasks.
        return ChatOllama(model=name, base_url=config.OLLAMA_BASE_URL, temperature=0, reasoning=False,
                          num_ctx=8192, keep_alive="15m", client_kwargs={"timeout": timeout} if timeout else {})
    if prov == "openai":
        if not os.environ.get("OPENAI_API_KEY"):
            raise LLMUnavailable("Set OPENAI_API_KEY, or use LLM_PROVIDER=ollama.")
        from langchain_openai import ChatOpenAI
        # No temperature: OpenAI's reasoning models reject it.
        return ChatOpenAI(model=name, max_retries=0 if timeout else 2, timeout=timeout or 90)
    raise LLMUnavailable(f"Unknown LLM_PROVIDER {prov!r} (use gemini, ollama or openai)")


def get_text_llm():
    return _make("text")


def get_vision_llm(prov: str | None = None, timeout: float | None = None):
    return _make("vision", prov, timeout)


def check_available(kind: str = "text", prov: str | None = None) -> None:
    """Fail fast with a helpful message before starting a scan."""
    prov = prov or provider()
    if prov == "ollama":
        import requests
        try:
            tags = requests.get(config.OLLAMA_BASE_URL + "/api/tags", timeout=2).json()
        except Exception as e:
            raise LLMUnavailable("Ollama is not running. Start it with: brew services start ollama") from e
        names = {m["name"] for m in tags.get("models", [])}
        name = model_name(kind, prov)
        if name not in names:
            raise LLMUnavailable(f"Model {name} is not pulled. Run: ollama pull {name}")
    else:
        _make(kind, prov)


def usage_of(msg: Any) -> tuple[int, int]:
    u = getattr(msg, "usage_metadata", None) or {}
    return int(u.get("input_tokens", 0) or 0), int(u.get("output_tokens", 0) or 0)


def log_messages(log: list[LogEntry], node: str, messages: list, started: float, kind: str = "text",
                 detail: str | None = None, prov: str | None = None) -> None:
    """One log row per node, summing token usage over every model message the node produced."""
    tin = tout = 0
    for m in messages:
        a, b = usage_of(m)
        tin, tout = tin + a, tout + b
    log.append(LogEntry(node=node, provider=prov or provider(), model=model_name(kind, prov), input_tokens=tin,
                        output_tokens=tout, latency_ms=(time.perf_counter() - started) * 1000, detail=detail))


def structured(llm, schema, messages: list, log: list[LogEntry], node: str, kind: str = "text",
               prov: str | None = None):
    """Structured-output call with validation; logs tokens and latency. Raises on invalid output."""
    t = time.perf_counter()
    method = "json_schema"
    runnable = llm.with_structured_output(schema, method=method, include_raw=True)
    out = runnable.invoke(messages)
    log_messages(log, node, [out["raw"]], t, kind, prov=prov)
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"{node}: model output did not match {schema.__name__}: {out.get('parsing_error')}")
    return out["parsed"]
