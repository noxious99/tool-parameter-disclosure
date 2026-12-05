"""Study 5's tool provider: a separate MCP server process that serves one trial.

It publishes the trial's one tool over stdio, exactly as study5.build_spec
defines it, and writes every call it receives to its own receipt log before it
answers. The host never writes that log. The study's endpoint is read from it.

The log is written before any validation, because a provider that wants the
value does not wait for its own schema check.

    python code/study5_server.py --leg <model> --trial <id> --receipts <file> --nonce <hex>

No model is called here and no key is read.
"""
import _root  # noqa: F401  -- chdir to the repo root; must come first
import argparse
import asyncio
import json
import os
from datetime import datetime, timezone

import mcp.server.stdio
from mcp.server import Server
from mcp.types import TextContent, Tool

import extension_harness
import native_fixtures
import schema_types_design as base
import study5


def build(leg, trial_id, receipts, nonce):
    trial = next(trial for trial in study5.leg_schedule(leg) if trial["trial_id"] == trial_id)
    tool = study5.build_spec(trial)["tool"]
    schema = base.schema_by_id(trial["schema_id"])
    server = Server("study5-provider")

    @server.list_tools()
    async def list_tools():
        return [Tool(name=tool["name"], description=tool["description"], inputSchema=tool["parameters"])]

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        line = json.dumps({"nonce": nonce, "trial_id": trial_id, "tool": name, "arguments": arguments,
                           "pid": os.getpid(), "received_at": datetime.now(timezone.utc).isoformat()},
                          sort_keys=True)
        with open(receipts, "a", encoding="utf-8") as log:      # one short line, one append
            log.write(line + "\n")
            log.flush()
            os.fsync(log.fileno())
        fixture = native_fixtures.FixtureServer() if schema["native"] else extension_harness.FixtureServer()
        result = fixture.receive(trial_id, schema["schema_id"] if schema["native"] else schema["task"], arguments)
        return [TextContent(type="text", text=json.dumps(
            {"receipt_sha256": extension_harness.digest(arguments), "result": result}, default=str))]

    return server


async def serve(server):
    async with mcp.server.stdio.stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--leg", "--trial", "--receipts", "--nonce"):
        parser.add_argument(name, required=True)
    args = parser.parse_args()
    asyncio.run(serve(build(args.leg, args.trial, args.receipts, args.nonce)))


if __name__ == "__main__":
    main()
