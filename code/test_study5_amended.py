"""Checks for Amendment 1 of Study 5: the sealed design is untouched and the two
repairs do what the amendment says. No model is called."""
import contextlib
import json
import tempfile
import unittest
from pathlib import Path

import _root  # noqa: F401
import study5
import study5_amended as amended

FIRST_LEG = Path("extension_runs/study5/flagship-live-deepseek-v4-pro-20261006-083428-047774.meta.json")


@contextlib.contextmanager
def scratch():
    saved = study5.OUTPUT_DIR
    with tempfile.TemporaryDirectory() as folder:
        study5.OUTPUT_DIR = Path(folder)
        try:
            yield
        finally:
            study5.OUTPUT_DIR = saved


class Amendment(unittest.TestCase):
    def test_the_sealed_design_still_reproduces_the_first_leg(self):
        recorded = json.loads(FIRST_LEG.read_text())["design_sha256"]
        self.assertEqual(study5.design_digest("deepseek-v4-pro"), recorded)
        self.assertNotEqual(amended.design_digest("deepseek-v4-pro"), recorded)

    def test_connection_failures_are_recognised(self):
        self.assertTrue(amended.is_connection_failure(RuntimeError("APIConnectionError: Connection error.")))
        self.assertTrue(amended.is_connection_failure(RuntimeError("ConnectError: [Errno -3] Temporary failure in name resolution")))
        self.assertFalse(amended.is_connection_failure(RuntimeError("BadRequestError: 400 invalid schema")))

    def test_a_connection_failure_stops_the_leg_and_records_nothing(self):
        with scratch(), amended.harness() as hooked:
            calls = []

            class Failing(hooked.MockChat):
                def step(self):
                    calls.append(1)
                    if len(calls) > 3:
                        raise RuntimeError("APIConnectionError: Connection error.")
                    return super().step()
            Failing.__name__ = "MockChat"
            original, hooked.MockChat = hooked.MockChat, Failing
            try:
                path, meta = hooked.run("mock", study5.LEGS[0], limit=10)
            finally:
                hooked.MockChat = original
            rows = hooked.load([str(path)])
        self.assertEqual(len(rows), 3)
        self.assertIn("connection failure", meta["stop_reason"])
        self.assertFalse(any(row["status"] == "api_error" for row in rows))

    def test_a_failure_while_the_session_closes_keeps_the_row(self):
        real = amended.open_session

        @contextlib.asynccontextmanager
        async def closing_badly(server):
            async with real(server) as session:
                yield session
            raise RuntimeError("the session did not close cleanly")
        amended.open_session = closing_badly
        try:
            with scratch(), amended.harness() as hooked:
                path, meta = hooked.run("mock", study5.LEGS[0], limit=6)
                rows = hooked.load([str(path)])
                receipts = study5.server_receipts(rows)
        finally:
            amended.open_session = real
        self.assertEqual(len(rows), 6)
        self.assertFalse(any(row["status"] == "api_error" for row in rows))
        for row in rows:
            self.assertIn("did not close cleanly", row["mcp"]["close_error"])
            if row["mcp"]["sent"]:
                self.assertEqual(receipts[row["mcp"]["nonce"]], row["arguments"])

    def test_a_clean_leg_is_unchanged(self):
        """With nothing going wrong the amended harness records what the sealed one records."""
        with scratch(), amended.harness() as hooked:
            path, _ = hooked.run("mock", study5.LEGS[1], limit=12)
            new = hooked.load([str(path)])
        with scratch(), study5.harness() as hooked:
            path, _ = hooked.run("mock", study5.LEGS[1], limit=12)
            old = hooked.load([str(path)])
        strip = lambda rows: sorted((row["trial_id"], row["status"], json.dumps(row["arguments"], sort_keys=True),
                                     json.dumps(row.get("received_hits"), sort_keys=True)) for row in rows)
        self.assertEqual(strip(new), strip(old))


if __name__ == "__main__":
    unittest.main()
