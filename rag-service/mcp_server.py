#!/usr/bin/env python3
"""MCP Server for Obsidian RAG - wraps the FastAPI /search endpoint."""

import os
import json
import logging
import urllib.request
import urllib.parse

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

SERVER_URL = os.environ.get("RAG_SERVER_URL", "http://localhost:8765")


def call_search(q: str, top_k: int = 5) -> dict:
    """Call the FastAPI /search endpoint."""
    url = f"{SERVER_URL}/search?q={urllib.parse.quote(q)}&top_k={top_k}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode())


# ---------- MCP server ----------
app = Server("obsidian-rag")


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="search_vault",
            description="Search the Obsidian vault for semantically related notes. Use this when the user asks about notes, knowledge, or information stored in their Obsidian vault.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query in natural language.",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Number of results to return (default 5, max 20).",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "search_vault":
        query = arguments.get("query", "")
        top_k = arguments.get("top_k", 5)
        if not query:
            return [types.TextContent(type="text", text="Error: query is required.")]
        try:
            result = call_search(query, top_k)
            lines = []
            lines.append(f"Query: {result['query']}  |  Results: {result['count']}")
            lines.append("")
            for i, r in enumerate(result["results"], 1):
                lines.append(f"--- Result {i} ---")
                lines.append(f"File: {r['file']}")
                lines.append(f"Title: {r['title']}")
                lines.append(f"Score: {r['score']}")
                lines.append(f"Content: {r['content'][:500]}")
                lines.append("")
            return [types.TextContent(type="text", text="\n".join(lines))]
        except Exception as e:
            log.error("MCP search error: %s", e)
            return [types.TextContent(type="text", text=f"Error: {e}")]
    else:
        return [types.TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())