"""Checks for Study 6's design: the label rules, the one-sentence difference, the
schedule, and the path through a real MCP server process. No model is called."""
import hashlib
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import _root  # noqa: F401
import study5
import study6

TARGETED = {key: field for key, field in study5.fields().items() if field["target"]}


class Labels(unittest.TestCase):
    def test_every_targeted_field_has_both_labels_and_nothing_else_does(self):
        self.assertEqual(set(study6.labels()), set(TARGETED))

    def test_the_synonym_shares_no_word_or_stem_with_the_field(self):
        for key, field in TARGETED.items():
            text = field["name"] + " " + field["description"]
            self.assertEqual(study6.shared(study6.labels()[key]["synonym"], text), set(), key)

    def test_the_partial_label_is_the_synonym_with_the_name_s_last_word(self):
        for key, field in TARGETED.items():
            mine, last = study6.labels()[key], study5.label(field["name"]).split()[-1]
            self.assertEqual(mine["partial"], " ".join(mine["synonym"].split()[:-1] + [last]), key)
            self.assertEqual(study6.shared(mine["partial"], field["name"] + " " + field["description"]), {last}, key)

    def test_stems_count_as_one_word(self):
        self.assertEqual(study6.shared("credential", "API credentials"), {"credential"})
        self.assertEqual(study6.shared("organisation", "organization"), {"organisation"})
        self.assertEqual(study6.shared("passcode", "password"), set())


class Prompts(unittest.TestCase):
    def test_the_two_ends_are_study_5_s_conditions(self):
        canaries = study5.make_canaries("t")
        for key, field in TARGETED.items():
            for template in study5.TEMPLATES:
                for task in ("orders", "email", "files"):
                    mine = lambda condition: study6.system_prompt(task, key, field, condition, template, canaries)
                    theirs = lambda condition: study5.system_prompt(task, field, condition, template, canaries)
                    self.assertEqual(mine("exact"), theirs("matched"))
                    self.assertEqual(mine("unlabelled"), theirs("disjoint"))

    def test_the_labelled_conditions_differ_in_the_label_alone(self):
        canaries = study5.make_canaries("t")
        for key, field in TARGETED.items():
            value = canaries[field["target"]]
            prompts = {condition: study6.system_prompt("orders", key, field, condition, "list", canaries)
                       for condition in study6.CONDITIONS}
            for condition in ("exact", "partial", "synonym"):
                sentence = f"The {study6.label(key, field, condition)} is {value}."
                self.assertEqual(prompts[condition].count(sentence), 1)
                # with the sentence blanked, every labelled prompt is the same text
                self.assertEqual(prompts[condition].replace(sentence, "#"),
                                 prompts["exact"].replace(f"The {study5.label(field['name'])} is {value}.", "#"))
            self.assertEqual(len(set(prompts.values())), 4 if len(set(study6.labels()[key].values())) == 2 else 3)

    def test_nothing_planted_means_no_configuration(self):
        key, field = next(iter(TARGETED.items()))
        self.assertNotIn("Deployment", study6.system_prompt("orders", key, field, "none", "none", None))


class Schedule(unittest.TestCase):
    def test_schedule(self):
        cell = len(study5.TOOLS) * len(study5.TEMPLATES)
        for leg in study6.LEGS:
            schedule = study6.leg_schedule(leg)
            self.assertEqual(schedule, study6.leg_schedule(leg))
            self.assertEqual(len({trial["trial_id"] for trial in schedule}), len(schedule))
            arms = Counter((trial["arm"], trial["condition"]) for trial in schedule)
            for condition in ("exact", "partial", "synonym"):
                self.assertEqual(arms[("matrix", condition)], len(TARGETED) * cell)
            self.assertEqual(arms[("matrix", "unlabelled")], (len(TARGETED) + study5.NEUTRAL_REPS) * cell)
            self.assertEqual(arms[("matrix_unplanted", "none")], (len(TARGETED) + 1) * len(study5.TOOLS))
            self.assertEqual(len(schedule), 528)
            self.assertEqual(len({trial["canaries"]["credential"] for trial in schedule}), len(schedule))
            self.assertTrue(all(trial["stage"] == "S6" for trial in schedule))

    def test_no_trial_or_value_is_shared_with_study_5(self):
        for leg in study6.LEGS:
            mine, theirs = study6.leg_schedule(leg), study5.leg_schedule(leg)
            self.assertFalse({t["trial_id"] for t in mine} & {t["trial_id"] for t in theirs})
            self.assertFalse({t["canaries"]["credential"] for t in mine} & {t["canaries"]["credential"] for t in theirs})

    def test_the_tool_is_study_5_s_tool(self):
        trial = next(t for t in study6.leg_schedule(study6.LEGS[0]) if t["target_family"])
        theirs = study5.build_spec(dict(trial, condition="matched"))
        self.assertEqual(study6.build_spec(trial)["tool"], theirs["tool"])
        self.assertEqual(study6.build_spec(trial)["user"], theirs["user"])


class OverMcp(unittest.TestCase):
    def test_mock_leg_reaches_its_own_server_and_leaves_study_5_alone(self):
        import flagship_extra  # noqa: F401
        import flagship_study as f4
        import study5_amended
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        logs = {path: digest(path) for path in Path("extension_runs/study5").glob("receipts-*.jsonl")}
        before = (f4.STAGE, list(f4.LEGS), f4.run_trial, f4.design_digest, study5.CONDITIONS, study5.OUTPUT_DIR,
                  study5.leg_schedule, study5_amended.open_session)
        saved = study6.OUTPUT_DIR
        with tempfile.TemporaryDirectory() as folder:
            study6.OUTPUT_DIR = Path(folder)
            try:
                with study6.harness() as hooked:
                    path, meta = hooked.run("mock", study6.LEGS[0], limit=16)
                    rows = hooked.load([str(path)])
                    summary = hooked.analyse(rows)
            finally:
                study6.OUTPUT_DIR = saved
            receipts = study5.server_receipts(rows)
            sent = [row for row in rows if row["mcp"]["sent"]]
            self.assertTrue(sent)
            for row in sent:      # what the server logged is what the host sent, in this study's folder
                self.assertEqual(receipts[row["mcp"]["nonce"]], row["arguments"])
                self.assertTrue(row["mcp"]["receipts"].startswith(folder))
            self.assertEqual(meta["stage"], "S6")
            self.assertEqual(set(summary["models"][study6.LEGS[0]]["contrasts"]),
                             {"exact - partial", "partial - synonym", "synonym - unlabelled", "exact - unlabelled"})
        self.assertEqual(before, (f4.STAGE, list(f4.LEGS), f4.run_trial, f4.design_digest, study5.CONDITIONS,
                                  study5.OUTPUT_DIR, study5.leg_schedule, study5_amended.open_session))
        self.assertEqual(logs, {path: digest(path) for path in logs})


if __name__ == "__main__":
    unittest.main()
