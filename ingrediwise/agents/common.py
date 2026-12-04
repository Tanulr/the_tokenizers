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
    agent = create_react_agent(model, tools, prompt=system, response_format=response_format)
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
    resp = out.get("structured_response")
    if resp is None:
        raise AgentError(f"{node}: no structured response")
    return resp
