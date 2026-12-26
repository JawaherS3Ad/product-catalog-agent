"""A scripted chat model, so the whole agent runs without a key.

The script plays the part of a model that makes mistakes: what matters in
these tests is what the code around the model lets through.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent import build_agent  # noqa: E402
from app.services.factory import build_search  # noqa: E402
from app.services.gateway import CatalogGateway  # noqa: E402


class ScriptedModel(BaseChatModel):
    script: list[Any]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedModel":
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        step = self.script[self.calls] if self.calls < len(self.script) else "(end of script)"
        self.calls += 1
        message = (
            AIMessage(step)
            if isinstance(step, str)
            else AIMessage(
                "",
                tool_calls=[
                    {"name": name, "args": args, "id": f"c{self.calls}-{n}"}
                    for n, (name, args) in enumerate(step)
                ],
            )
        )
        return ChatResult(generations=[ChatGeneration(message=message)])


class Conversation:
    """Talks to one agent and keeps the tool results of the latest turn."""

    def __init__(self, script: list[Any], **parts: Any):
        self.model = ScriptedModel(script=script)
        self.agent = build_agent(self.model, checkpointer=InMemorySaver(), **parts)
        self.config = {"configurable": {"thread_id": "test"}}
        self.state: dict[str, Any] = {}

    def say(self, text: str) -> str:
        self.state = asyncio.run(
            self.agent.ainvoke({"messages": [HumanMessage(text)]}, self.config)
        )
        return self.state["messages"][-1].text

    @property
    def results(self) -> list[dict[str, Any]]:
        latest: list[dict[str, Any]] = []
        for message in self.state["messages"]:
            if isinstance(message, HumanMessage):
                latest = []
            elif isinstance(message, ToolMessage):
                latest.append(json.loads(message.content))
        return latest

    @property
    def shortlist(self) -> dict[str, int]:
        return {i["id"]: i["quantity"] for i in self.state["shortlist"]}


@pytest.fixture(scope="session")
def gateway() -> CatalogGateway:
    return CatalogGateway()


@pytest.fixture(scope="session")
def search(gateway: CatalogGateway) -> Any:
    """Without cards, so regenerating app/cards.json cannot change these tests."""
    return build_search(gateway, cards={})


@pytest.fixture()
def chat(gateway: CatalogGateway, search: Any) -> Any:
    return lambda *script, **parts: Conversation(
        list(script), **{"gateway": gateway, "search": search, **parts}
    )
