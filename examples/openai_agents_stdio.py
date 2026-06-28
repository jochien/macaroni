"""Use Macaroni as a local MCP server from the OpenAI Agents SDK.

    pip install openai-agents
    python examples/openai_agents_stdio.py

Macaroni runs as a local stdio subprocess — replace the command path with your own
absolute path to `roni-mcp` (e.g. <repo>/.venv/bin/roni-mcp).
"""
import asyncio

from agents import Agent, Runner
from agents.mcp import MCPServerStdio


async def main() -> None:
    async with MCPServerStdio(
        params={"command": "/ABSOLUTE/PATH/TO/macaroni/.venv/bin/roni-mcp"},
    ) as macaroni:
        agent = Agent(
            name="Mac assistant",
            instructions="You can read and send the user's iMessages via Macaroni.",
            mcp_servers=[macaroni],
        )
        result = await Runner.run(agent, "Show me my 3 most recent messages.")
        print(result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
