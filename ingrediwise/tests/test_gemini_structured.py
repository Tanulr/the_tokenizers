"""Gemini's final schema request must end with a user turn."""
from unittest.mock import Mock

from langchain_core.messages import AIMessage, HumanMessage

from ingrediwise.agents import common


def test_gemini_schema_request_ends_in_user_message(monkeypatch):
    model = Mock()
    fake_agent = Mock()
    fake_agent.invoke.return_value = {"messages": [HumanMessage("input"), AIMessage("analysis")]}
    create = Mock(return_value=fake_agent)
    structured = Mock(return_value={"ok": True})
    monkeypatch.setattr("langgraph.prebuilt.create_react_agent", create)
    monkeypatch.setattr(common.llm, "provider", lambda: "gemini")
    monkeypatch.setattr(common.llm, "get_text_llm", lambda: model)
    monkeypatch.setattr(common.llm, "structured", structured)
    assert common.run_react("food_agent", [], "system", "input", dict, []) == {"ok": True}
    assert create.call_args.kwargs["response_format"] is None
    assert isinstance(structured.call_args.args[2][-1], HumanMessage)


def test_other_provider_preserves_langgraph_schema_step(monkeypatch):
    fake_agent = Mock()
    fake_agent.invoke.return_value = {"messages": [], "structured_response": {"ok": True}}
    create = Mock(return_value=fake_agent)
    monkeypatch.setattr("langgraph.prebuilt.create_react_agent", create)
    monkeypatch.setattr(common.llm, "provider", lambda: "anthropic")
    monkeypatch.setattr(common.llm, "get_text_llm", Mock())
    assert common.run_react("food_agent", [], "system", "input", dict, []) == {"ok": True}
    assert create.call_args.kwargs["response_format"] is dict
