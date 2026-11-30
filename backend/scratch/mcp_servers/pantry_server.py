"""A tiny MCP server: a fake kitchen pantry the agent can look into.

MCP (Model Context Protocol) is a standard way to offer tools to *any* agent
framework. The server lists its tools (name + JSON schema from the type hints +
docstring); a client (here, ADK's McpToolset) asks for that list and forwards
the model's tool calls. The agent never imports this file: it only talks to it.

Two ways to run the same server ("transports"):

  stdio  The client starts this file as a child process and talks to it through
         stdin/stdout. Nothing to start by hand; it lives and dies with the agent.
         ADK does this for you when MCP_MODE=stdio.

  http   A normal web server you start yourself; any client on the network can
         connect to http://127.0.0.1:8001/mcp. This is how a "remote" MCP server
         (someone else's service, or one on Cloud Run) works.
             uv run --project backend python backend/scratch/mcp_servers/pantry_server.py --http

Note: in stdio mode, stdout IS the protocol channel, so never print() here.
Log to stderr instead.

This uses mcp 2.x, where the class most tutorials call `FastMCP` is `MCPServer`.
"""

import sys

from mcp.server.mcpserver import MCPServer

server = MCPServer(
    name="pantry",
    instructions="Look up what ingredients the user has at home.",
)

# Fake data. A real server would read a database or call an API.
PANTRY: dict[str, str] = {
    "eggs": "6",
    "spaghetti": "500 g",
    "parmesan": "80 g",
    "garlic": "1 bulb",
    "chickpeas": "2 tins",
    "spinach": "200 g",
    "lemon": "1",
    "olive oil": "plenty",
}


# The decorator registers the function as an MCP tool. Its name, parameter types
# and docstring become the tool's schema, which is exactly what the model sees.
@server.tool()
def list_pantry() -> dict[str, str]:
    """List every ingredient the user has at home, with the amount."""
    print("[pantry] list_pantry called", file=sys.stderr)
    return PANTRY


@server.tool()
def check_pantry(ingredient: str) -> dict[str, str | bool]:
    """Check whether the user has one ingredient at home, and how much.

    Args:
        ingredient: The ingredient name, e.g. "eggs".
    """
    print(f"[pantry] check_pantry({ingredient!r})", file=sys.stderr)
    key = ingredient.strip().lower()
    if key in PANTRY:
        return {"ingredient": key, "have": True, "amount": PANTRY[key]}
    return {"ingredient": key, "have": False}


if __name__ == "__main__":
    if "--http" in sys.argv:
        # Port 8001 because `adk web` already uses 8000.
        server.run(transport="streamable-http", host="127.0.0.1", port=8001)
    else:
        server.run()  # stdio: wait for a client on stdin/stdout
