"""Shared helper for tool-using agents: step limit, structured output, token logging."""
from __future__ import annotations

import time
import warnings

from ingrediwise import config, llm
from ingrediwise.schemas import LogEntry

warnings.filterwarnings("ignore", message=".*create_react_agent has been moved.*")


class AgentError(RuntimeError):
    pass


def run_react(node: str, tools: list, system: str, user: str, response_format, log: list[LogEntry],
              kind: str = "text"):
    """Run a ReAct agent with at most config.AGENT_MAX_TOOL_CALLS tool calls; return its
    validated structured response."""
    from langgraph.errors import GraphRecursionError
    from langgraph.prebuilt import create_react_agent

    model = llm.get_vision_llm() if kind == "vision" else llm.get_text_llm()
    # Gemini rejects assistant-prefilled requests. LangGraph's separate structured
    # response step sends the completed agent conversation ending in an AIMessage.
    # Finish that step explicitly with a user turn for Gemini instead.
    gemini = llm.provider() in {"gemini", "vertex"}
    agent = create_react_agent(model, tools, prompt=system,
                              response_format=None if gemini else response_format)
    t = time.perf_counter()
    # Each tool call costs 2 graph steps (model + tool); +3 for the final answer and structured output.
    limit = 2 * config.AGENT_MAX_TOOL_CALLS + 3
    try:
        out = agent.invoke({"messages": [("user", user)]}, {"recursion_limit": limit})
    except GraphRecursionError as e:
        llm.log_messages(log, node, [], t, kind, detail="step limit hit")
        raise AgentError(f"{node}: exceeded {config.AGENT_MAX_TOOL_CALLS} tool calls") from e
    msgs = out.get("messages", [])
    n_tools = sum(1 for m in msgs if type(m).__name__ == "ToolMessage")
    llm.log_messages(log, node, msgs, t, kind, detail=f"{n_tools} tool calls")
    if gemini:
        from langchain_core.messages import HumanMessage, SystemMessage
        return llm.structured(model, response_format,
                              [SystemMessage(system), *msgs, HumanMessage(
                                  "Return the structured response for the analysis above using the requested schema.")],
                              log, f"{node}_structured", kind)
    resp = out.get("structured_response")
    if resp is None:
        raise AgentError(f"{node}: no structured response")
    return resp
