"""Play the three demo conversations with the real chat model and save them.

    python demo/run_demo.py

The customer lines are fixed. Everything else in the transcripts is what the
agent and its tools really returned.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agent import build_agent  # noqa: E402
from app.model import DEFAULT_CHAT_MODEL, build_model  # noqa: E402

DEMOS = {
    "1_ambiguous_query": ["cable gland pg16", "the brass one", "add 5 of them"],
    "2_shortlist": [
        "I need 5 of the M16 hex bolt",
        "add 3 more of those",
        "also one 18W LED panel please, add it",
        "show me my shortlist",
    ],
    "3_errors": [
        "do you have safety boots size 9?",
        "add -2 ceiling fans",
        "add P-9999 to my list",
        "do you sell office chairs?",
        "ada gam epoksi?",
    ],
}


def transcript(messages: list) -> str:
    lines = []
    for m in messages:
        if isinstance(m, HumanMessage):
            lines.append(f"\n**Customer:** {m.text}\n")
        elif isinstance(m, AIMessage):
            lines += [f"- calls `{c['name']}({json.dumps(c['args'])})`" for c in m.tool_calls]
            if m.text:
                lines.append(f"\n**Agent:** {m.text}\n")
        elif isinstance(m, ToolMessage):
            lines.append(f"- returns ({len(m.text)} characters) `{m.text}`")
    return "\n".join(lines).strip() + "\n"


async def main() -> None:
    agent = build_agent(build_model(calls_per_minute=10))
    model = os.getenv("CHAT_MODEL", DEFAULT_CHAT_MODEL)
    for name, customer in DEMOS.items():
        config = {"configurable": {"thread_id": name}}
        state: dict = {}
        for line in customer:
            state = await agent.ainvoke({"messages": [HumanMessage(line)]}, config)
            print(f"  {name}: {line}", flush=True)
        path = ROOT / "demo" / f"{name}.md"
        ledger = "\n".join(f"- `{json.dumps(line)}`" for line in state.get("ledger", []))
        path.write_text(
            f"# {name}\n\nChat model: `{model}`\n\n{transcript(state['messages'])}\n## Ledger\n\n{ledger or 'No changes.'}\n",
            encoding="utf-8",
        )
        print(f"{path.name}: shortlist {[(i['name'], i['quantity']) for i in state['shortlist']]}")


if __name__ == "__main__":
    asyncio.run(main())
