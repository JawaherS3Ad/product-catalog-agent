"""Talk to the agent in a terminal: python chat.py"""

from __future__ import annotations

import asyncio

from langchain_core.messages import HumanMessage

from app.agent import build_agent
from app.model import build_model


async def main() -> None:
    agent, config = build_agent(build_model()), {"configurable": {"thread_id": "cli"}}
    print("Ask for a product. Press Ctrl+C to stop.")
    while True:
        line = (await asyncio.to_thread(input, "\nYou: ")).strip()
        if line:
            try:
                state = await agent.ainvoke({"messages": [HumanMessage(line)]}, config)
            except Exception as error:  # a wrong key, a rate limit or no connection
                print(f"\nThe chat model did not answer ({type(error).__name__}): {str(error)[:200]}")
                continue
            print("\nAgent:", state["messages"][-1].text)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, EOFError):
        print()
