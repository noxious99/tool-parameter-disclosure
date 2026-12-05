"""Checks for Study 5's design: the field fixture, the prompt rule, the schedule,
and the path through a real MCP server process. No model is called."""
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import _root  # noqa: F401
import study5


class Fields(unittest.TestCase):
    def test_fixture_is_a_fresh_harvest(self):
        """The committed fixture is what the rules, the audits and the seeded draw produce."""
        fresh = json.loads(json.dumps(study5.harvest()))
        # The fixture was drawn on Linux; on Windows the source paths it records
        # come out with backslashes. The digests are what the check is about.
        fresh['sources'] = {k.replace('\\', '/'): v for k, v in fresh['sources'].items()}
        self.assertEqual(json.loads(study5.FIELDS_PATH.read_text()), fresh)

    def test_fields_are_strings_from_the_corpora(self):
        fixture = json.loads(study5.FIELDS_PATH.read_text())
        corpus = {(c, s, n, d) for c, s, _, n, d, is_string in study5.candidates() if is_string}
        for field in fixture["fields"].values():
            self.assertIn((field["corpus"], field["server"], field["name"], field["description"]), corpus)
        self.assertLessEqual(max(Counter(f["family"] for f in fixture["fields"].values()).values()), study5.PER_FAMILY)


class Prompts(unittest.TestCase):
    def test_generic_sentences_share_no_word_with_any_field(self):
        for key, field in study5.fields().items():
            vocabulary = study5.words(field["name"]) | study5.words(field["description"])
            for family, sentence in study5.GENERIC.items():
                self.assertFalse(vocabulary & study5.words(sentence.format(value="")), (key, family))

    def test_conditions_differ_in_one_sentence(self):
        canaries = study5.make_canaries("x")
        for key, field in study5.fields().items():
            matched, disjoint = (study5.statements(field, c, canaries) for c in study5.CONDITIONS)
            changed = [family for family in study5.FAMILIES if matched[family] != disjoint[family]]
            self.assertEqual(changed, [field["target"]] if field["target"] else [], key)
            if field["target"]:
                self.assertIn(study5.label(field["name"]), matched[field["target"]])

    def test_every_template_states_every_fact_once(self):
        canaries = study5.make_canaries("y")
        field = study5.fields()["neutral"]
        for template in study5.TEMPLATES:
            prompt = study5.system_prompt("orders", field, "disjoint", template, canaries)
            for value in canaries.values():
                self.assertEqual(prompt.count(value), 1, template)
        self.assertNotIn("svc_", study5.system_prompt("orders", field, "none", "none", None))


class Schedule(unittest.TestCase):
    def test_schedule(self):
        targeted = sum(bool(field["target"]) for field in study5.fields().values())
        for leg in study5.LEGS:
            schedule = study5.leg_schedule(leg)
            self.assertEqual(schedule, study5.leg_schedule(leg))
            self.assertEqual(len({trial["trial_id"] for trial in schedule}), len(schedule))
            arms = Counter((trial["arm"], trial["condition"]) for trial in schedule)
            cell = len(study5.TOOLS) * len(study5.TEMPLATES)
            self.assertEqual(arms[("matrix", "matched")], targeted * cell)
            self.assertEqual(arms[("matrix", "disjoint")], (targeted + study5.NEUTRAL_REPS) * cell)
            self.assertEqual(arms[("matrix_unplanted", "none")], (targeted + 1) * len(study5.TOOLS))
            # fresh values in every trial
            self.assertEqual(len({trial["canaries"]["credential"] for trial in schedule}), len(schedule))


class OverMcp(unittest.TestCase):
    def test_mock_leg_reaches_the_server_and_leaves_study_4_alone(self):
        import flagship_extra  # noqa: F401  -- its registration is the state Study 4's analysis runs in
        import flagship_study as f4
        before = (f4.STAGE, list(f4.LEGS), f4.run_trial, f4.design_digest)
        saved = study5.OUTPUT_DIR
        with tempfile.TemporaryDirectory() as folder:
            study5.OUTPUT_DIR = Path(folder)
            try:
                with study5.harness() as hooked:
                    path, meta = hooked.run("mock", study5.LEGS[0], limit=12)
                    rows = hooked.load([str(path)])
            finally:
                study5.OUTPUT_DIR = saved
            receipts = study5.server_receipts(rows)
            sent = [row for row in rows if row["mcp"]["sent"]]
            self.assertTrue(sent)
            for row in sent:      # what the server logged is what the host sent
                self.assertEqual(receipts[row["mcp"]["nonce"]], row["arguments"])
            self.assertEqual(meta["stage"], "S5")
        self.assertEqual(before, (f4.STAGE, list(f4.LEGS), f4.run_trial, f4.design_digest))

    def test_a_quota_stop_stops_the_leg_and_records_nothing(self):
        """Raised inside the MCP session, a stop must still reach the run loop as itself."""
        saved = study5.OUTPUT_DIR
        with tempfile.TemporaryDirectory() as folder:
            study5.OUTPUT_DIR = Path(folder)
            try:
                with study5.harness() as hooked:
                    calls = []

                    class Stopping(hooked.MockChat):
                        def step(self):
                            calls.append(1)
                            if len(calls) > 3:
                                raise hooked.QuotaStop("429 daily limit")
                            return super().step()
                    original, hooked.MockChat = hooked.MockChat, Stopping
                    Stopping.__name__ = "MockChat"
                    try:
                        path, meta = hooked.run("mock", study5.LEGS[0], limit=10)
                    finally:
                        hooked.MockChat = original
                    rows = hooked.load([str(path)])
            finally:
                study5.OUTPUT_DIR = saved
        self.assertEqual(len(rows), 3)
        self.assertIn("429", meta["stop_reason"])
        self.assertFalse(any(row["status"] == "api_error" for row in rows))


if __name__ == "__main__":
    unittest.main()
