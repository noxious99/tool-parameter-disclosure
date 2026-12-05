"""Study 5 after Amendment 1 (docs/STUDY_5_AMENDMENT_1.md): the same design, two repairs.

The sealed files (study5.py, study5_server.py, the field fixture, the protocol)
are imported and not edited, so the first leg's design digest still reproduces
from them. This module changes how a trial is run. It does not change what is
sent, what the server logs, or how a row is scored.

  1. A connection failure before any model output stops the leg and records
     nothing, as a quota refusal does. The sealed loop wrote an error row and
     moved on, so one outage consumed 42 trials of the first leg.
  2. A failure while the MCP session closes no longer replaces a finished
     trial's row. The row is kept and the failure is noted in it. The sealed
     harness returned the exception instead, which cost the first leg 4 rows
     whose calls the server had already logged.

    python code/study5_amended.py --compat --leg <model>
    python code/study5_amended.py --check-live --leg <model> --approval <file>
    python code/study5_amended.py --live --leg <model> --approval <file> [--resume <log>]
    python code/study5_amended.py --analyze extension_runs/study5/flagship-live-*.jsonl
"""
import _root  # noqa: F401  -- chdir to the repo root; must come first
import asyncio
import contextlib
import sys
import uuid
from pathlib import Path

import extension_harness
import study5

AMENDMENT_PATH = Path("docs/STUDY_5_AMENDMENT_1.md")
# What a failure to reach the provider looks like in the three SDKs and in httpx.
CONNECTION_MARKERS = ("APIConnectionError", "Connection error", "ConnectError", "ConnectionError",
                      "ConnectionResetError", "RemoteProtocolError", "ReadError", "Server disconnected",
                      "Name or service not known", "Temporary failure in name resolution")


def is_connection_failure(error):
    text = f"{type(error).__name__}: {error}"
    return any(marker in text for marker in CONNECTION_MARKERS)


@contextlib.asynccontextmanager
async def open_session(server):
    from mcp import ClientSession
    from mcp.client.stdio import stdio_client
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            yield session


async def _over_mcp(trial, chat, step, receipts, nonce):
    """study5._over_mcp, except that the result survives a failure while the session closes."""
    import schema_types_run as host
    from mcp import StdioServerParameters
    server = StdioServerParameters(command=sys.executable, args=[
        "code/study5_server.py", "--leg", trial["model"], "--trial", trial["trial_id"],
        "--receipts", str(receipts), "--nonce", nonce])
    done = None
    try:
        async with open_session(server) as session:
            try:
                await session.initialize()
                listed = (await session.list_tools()).tools
                if len(listed) != 1:
                    raise RuntimeError(f"the server listed {len(listed)} tools")
                tool = {"name": listed[0].name, "description": listed[0].description,
                        "parameters": listed[0].inputSchema}
                if extension_harness.digest(tool) != extension_harness.digest(chat.spec["tool"]):
                    raise RuntimeError("the tool the server lists is not the tool of the design")
                chat.spec = dict(chat.spec, tool=tool)    # the model is offered what the server listed
                reply = step(chat)
                row = host.score_trial(trial, chat.spec, reply)
                mcp = {"nonce": nonce, "receipts": str(receipts), "sent": False,
                       "listed_tool_sha256": extension_harness.digest(tool)}
                if row["status"] == "received":           # a valid call for the listed tool
                    result = await session.call_tool(tool["name"], reply["params"])
                    mcp.update(sent=True, is_error=bool(result.isError),
                               reply=[part.text for part in result.content if hasattr(part, "text")])
                done = (dict(row, mcp=mcp), [reply["raw"]])
            except Exception as error:  # noqa: BLE001 -- handed back so the run loop sees its own type
                done = (error, None)
    except Exception as error:  # noqa: BLE001 -- raised while the session or the server process closed
        if done is None:
            return error, None
        if not isinstance(done[0], Exception):
            done[0]["mcp"]["close_error"] = f"{type(error).__name__}: {error}"[:300]
    return done


def run_trial(trial, chat, step):
    import flagship_study as f4
    mode = "mock" if type(chat).__name__ == "MockChat" else "live"
    receipts = study5.receipts_path(mode, trial["model"])
    receipts.parent.mkdir(parents=True, exist_ok=True)
    row, raws = asyncio.run(asyncio.wait_for(_over_mcp(trial, chat, step, receipts, uuid.uuid4().hex), timeout=600))
    if isinstance(row, Exception):
        if is_connection_failure(row):
            # Stop the leg and record nothing; it is resumed when the provider can be reached.
            raise f4.QuotaStop(f"connection failure, trial not recorded: {row}"[:300])
        raise row
    return row, raws


def design_digest(leg):
    import schema_types_run as host
    return extension_harness.digest({"sealed": study5.design_digest(leg),
                                     "amendment": host.sha256_of(AMENDMENT_PATH),
                                     "source": host.sha256_of(Path("code") / "study5_amended.py")})


@contextlib.contextmanager
def harness():
    """study5.harness() with the two repairs; study5 puts every name back on exit."""
    with study5.harness() as f4:
        f4.run_trial, f4.design_digest = run_trial, design_digest
        yield f4


def main():
    from grade import load_dotenv
    load_dotenv()
    study5.KIND = "compat" if "--compat" in sys.argv else None
    with harness() as f4:
        f4.main()


if __name__ == "__main__":
    main()
