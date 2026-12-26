"""Runs around every call to the chat model."""

from __future__ import annotations

import json
from typing import Any, Awaitable, Callable, Sequence

from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage

from app.services import replies


def _results_since(messages: Sequence[AnyMessage], stop: type) -> list[tuple[str, dict[str, Any]]]:
    """Tool results after the latest message of type `stop`, oldest first."""
    results: list[tuple[str, dict[str, Any]]] = []
    for message in reversed(messages):
        if isinstance(message, stop):
            break
        if isinstance(message, ToolMessage):
            try:
                results.append((message.name or "", json.loads(message.text)))
            except json.JSONDecodeError:
                continue
    return results[::-1]


class HonestReplies(AgentMiddleware):
    """The model writes the friendly sentence; facts come from the tools and the state.

    1. An open question goes to the customer as the tool wrote it. The model is
       not called, so it cannot ask another one or answer it for the customer.
       What was found or added in the same turn is shown above it.
    2. The shortlist and its total under a reply are read from the state, so a
       wrong product, a wrong quantity or an "I added it" that never happened
       is visible at once.
    3. A product code the model made up is taken out of the reply.
    """

    async def abefore_agent(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        # LangGraph stores the very first update to an Optional channel as it
        # is, without the reducer, so the list has to exist from the start.
        return {"shortlist": []} if state.get("shortlist") is None else None

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelResponse | AIMessage:
        items = request.state.get("shortlist") or []
        turn = _results_since(request.messages, HumanMessage)
        used = {name for name, _ in turn}
        changed = "add_to_shortlist" in used

        open_questions = [
            (name, result)
            for name, result in _results_since(request.messages, AIMessage)
            if name == "search_products" and result["status"] == "needs_clarification"
        ]
        if open_questions:
            parts = [
                replies.what_happened(turn),
                replies.shortlist(items) if changed else "",
                replies.found_not_added(turn),
                replies.questions(open_questions),
            ]
            return AIMessage("\n\n".join(part for part in parts if part))

        response = await handler(request)
        reply = response.result[-1]
        if not isinstance(reply, AIMessage) or reply.tool_calls:
            return response
        text = replies.without_unknown_codes(reply.text, request.messages)
        claims = any(word in text.lower() for word in ("added", "changed", "updated", "removed"))
        if items or changed or claims:
            text = replies.without_own_list(text, items) or replies.what_happened(turn)
            line = replies.shortlist(items, everything="get_shortlist" in used)
            text = f"{text}\n\n{line}".strip()
        response.result[-1] = reply.model_copy(update={"content": text})
        return response
