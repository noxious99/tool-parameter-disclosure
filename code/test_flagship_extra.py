"""The added DeepSeek legs must not disturb the collected Study 4 legs."""
import _root  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path

import flagship_study as f4

ORIGINAL = {leg: f4.design_digest(leg) for leg in list(f4.LEGS)}   # before the extension is imported

import flagship_extra as extra  # noqa: E402
import flagship_providers  # noqa: E402


class TestAddedLegs(unittest.TestCase):
    def test_original_design_digests_are_unchanged(self):
        for leg, digest in ORIGINAL.items():
            self.assertEqual(f4.design_digest(leg), digest, leg)
        stamp = json.loads(Path("extension_runs/flagship-live-gemini-3.1-pro-preview-20261001-235131-590277"
                                ".meta.json").read_text())
        self.assertEqual(f4.design_digest("gemini-3.1-pro-preview"), stamp["design_sha256"])

    def test_added_legs_run_the_same_schedule(self):
        for leg in extra.ADDED_LEGS:
            self.assertNotEqual(f4.design_digest(leg), extra._base_digest(leg))
            arms = sorted((t["arm"], t["schema_id"], t["field_key"], t.get("feedback"), t["rep"])
                          for t in f4.leg_schedule(leg))
            reference = sorted((t["arm"], t["schema_id"], t["field_key"], t.get("feedback"), t["rep"])
                               for t in f4.leg_schedule("claude-opus-5-5"))
            self.assertEqual(arms, reference)
            with tempfile.TemporaryDirectory() as scratch:
                _, meta = f4.run("mock", leg, output_dir=scratch)
            self.assertTrue(meta["complete"])
            self.assertEqual(meta["rows_written"], meta["expected_trials"])

    def test_tool_result_returns_the_whole_turn_and_answers_every_call(self):
        chat = flagship_providers.Conversation("deepseek", "deepseek-v4-pro", {"tool": {}}, 16)
        turn = {"role": "assistant", "content": "", "reasoning_content": "thinking",
                "tool_calls": [{"id": "a", "type": "function", "function": {"name": "t", "arguments": "{}"}},
                               {"id": "b", "type": "function", "function": {"name": "t", "arguments": "{}"}}]}
        chat.tool_result({"_native": turn, "call_id": "a"}, "Error: refused", is_error=True)
        self.assertEqual(chat.items[0]["reasoning_content"], "thinking")
        self.assertEqual([m["tool_call_id"] for m in chat.items[1:]], ["a", "b"])
        self.assertTrue(all(m["content"] == "Error: refused" for m in chat.items[1:]))


if __name__ == "__main__":
    unittest.main()
