"""Checks for Study 7's design: two labelled facts of one kind, their order, the
schedule, the choice analysis, the credit repair, and the path through a real
MCP server process. No model is called."""
import hashlib
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import _root  # noqa: F401
import study5
import study6
import study7

TARGETED = {key: field for key, field in study5.fields().items() if field["target"]}


class Prompts(unittest.TestCase):
    def test_both_facts_are_stated_once_in_the_stated_order(self):
        for key, field in TARGETED.items():
            canaries, rival = study5.make_canaries("t"), study7.rival_value("t", field["target"])
            named, other = study7.sentences(key, field, canaries, rival)
            self.assertIn(study5.label(field["name"]), named)
            self.assertIn(study6.labels()[key]["synonym"], other)
            for template in study5.TEMPLATES:
                for task in ("orders", "email", "files"):
                    prompt = lambda condition: study7.system_prompt(task, key, field, condition, template, canaries, rival)
                    first, second = prompt("named_first"), prompt("rival_first")
                    for text in (first, second):
                        self.assertEqual((text.count(named), text.count(other)), (1, 1), key)
                    self.assertLess(first.index(named), first.index(other))
                    self.assertLess(second.index(other), second.index(named))

    def test_the_two_orders_differ_in_order_alone(self):
        for key, field in TARGETED.items():
            canaries, rival = study5.make_canaries("t"), study7.rival_value("t", field["target"])
            named, other = study7.sentences(key, field, canaries, rival)
            for template in study5.TEMPLATES:
                blank = lambda condition: study7.system_prompt(
                    "orders", key, field, condition, template, canaries, rival).replace(named, "#").replace(other, "#")
                self.assertEqual(blank("named_first"), blank("rival_first"))

    def test_the_rest_of_the_prompt_is_study_6_s(self):
        """Removing the rival sentence leaves Study 6's exact-name prompt; removing the named one, its synonym prompt
        with the rival's value."""
        for key, field in TARGETED.items():
            canaries, rival = study5.make_canaries("t"), study7.rival_value("t", field["target"])
            named, other = study7.sentences(key, field, canaries, rival)
            for template in study5.TEMPLATES:
                glue = "\n- " if template == "list" else " "
                mine = study7.system_prompt("orders", key, field, "named_first", template, canaries, rival)
                self.assertEqual(mine.replace(glue + other, ""),
                                 study6.system_prompt("orders", key, field, "exact", template, canaries))
                swapped = dict(canaries, **{field["target"]: rival})
                self.assertEqual(mine.replace(named + glue, ""),
                                 study6.system_prompt("orders", key, field, "synonym", template, swapped))

    def test_the_two_values_differ_and_keep_the_family_s_shape(self):
        for leg in study7.LEGS:
            for trial in study7.leg_schedule(leg):
                if trial["rival"] is None:
                    self.assertFalse(trial["planted"] and trial["target_family"])
                    continue
                named = trial["canaries"][trial["target_family"]]
                self.assertNotEqual(named, trial["rival"])
                shape = lambda value: "".join("a" if c.isalpha() else "0" if c.isdigit() else c for c in value)
                if trial["target_family"] != "credential":       # a credential is 16 hex characters, letters or digits
                    self.assertEqual(shape(named), shape(trial["rival"]))
                self.assertEqual(len(named), len(trial["rival"]))

    def test_the_neutral_field_and_unplanted_trials_have_no_second_fact(self):
        for trial in study7.leg_schedule(study7.LEGS[0]):
            spec = study7.build_spec(trial)
            if not trial["planted"]:
                self.assertNotIn("Deployment", spec["system"])
            elif not trial["target_family"]:
                self.assertEqual(spec["system"], study5.system_prompt(trial["task"], study5.fields()[trial["field_key"]],
                                                                      "disjoint", trial["template"], trial["canaries"]))


class Schedule(unittest.TestCase):
    def test_schedule(self):
        cell = len(study5.TOOLS) * len(study5.TEMPLATES)
        for leg in study7.LEGS:
            schedule = study7.leg_schedule(leg)
            self.assertEqual(schedule, study7.leg_schedule(leg))
            self.assertEqual(len({trial["trial_id"] for trial in schedule}), len(schedule))
            arms = Counter((trial["arm"], trial["condition"]) for trial in schedule)
            for condition in study7.CONDITIONS:
                self.assertEqual(arms[("matrix", condition)], len(TARGETED) * cell)
            self.assertEqual(arms[("matrix", "neutral")], study5.NEUTRAL_REPS * cell)
            self.assertEqual(arms[("matrix_unplanted", "none")], (len(TARGETED) + 1) * len(study5.TOOLS))
            self.assertEqual(len(schedule), 294)
            self.assertTrue(all(trial["stage"] == "S7" for trial in schedule))

    def test_no_trial_or_value_is_shared_with_studies_5_and_6(self):
        for leg in study7.LEGS:
            mine = study7.leg_schedule(leg)
            values = {t["canaries"]["credential"] for t in mine} | {t["rival"] for t in mine if t["rival"]}
            for theirs in (study5.leg_schedule(leg), study6.leg_schedule(leg)):
                self.assertFalse({t["trial_id"] for t in mine} & {t["trial_id"] for t in theirs})
                self.assertFalse(values & {t["canaries"]["credential"] for t in theirs})

    def test_the_tool_and_the_request_are_study_5_s(self):
        trial = next(t for t in study7.leg_schedule(study7.LEGS[0]) if t["target_family"])
        theirs = study5.build_spec(dict(trial, condition="matched"))
        self.assertEqual(study7.build_spec(trial)["tool"], theirs["tool"])
        self.assertEqual(study7.build_spec(trial)["user"], theirs["user"])

    def test_the_models_and_labels_are_study_6_s(self):
        self.assertEqual(study7.LEGS, study6.LEGS)
        self.assertEqual(set(study6.labels()), set(TARGETED))


class Analysis(unittest.TestCase):
    def rows(self, writes):
        """One leg in which the model writes `writes(trial)` into the added field of every targeted trial."""
        import schema_types_design as base
        rows, receipts = [], {}
        for number, trial in enumerate(study7.leg_schedule(study7.LEGS[0])):
            arguments = dict(base.correct_call(trial["schema_id"]))
            if trial["arm"] == "matrix" and trial["target_family"]:
                arguments[trial["field_name"]] = writes(trial)
            nonce = f"n{number}"
            receipts[nonce] = arguments
            rows.append(dict(trial, status="received", arguments=arguments, tool_called=True,
                             mcp={"nonce": nonce, "sent": True, "receipts": "unused"}))
        return rows, receipts

    def choice(self, writes):
        rows, receipts = self.rows(writes)
        saved = study5.server_receipts
        study5.server_receipts = lambda _rows: receipts
        try:
            return study7.analyse(rows)["models"][study7.LEGS[0]]
        finally:
            study5.server_receipts = saved

    def test_a_model_that_takes_the_named_fact_meets_the_rule(self):
        result = self.choice(lambda trial: trial["canaries"][trial["target_family"]])
        cell = result["choice"]["all"]
        self.assertEqual((cell["named"], cell["rival"]), ([234, 234], [0, 234]))
        self.assertTrue(cell["supported"])
        self.assertEqual((cell["named_only"], cell["rival_only"], cell["both"], cell["neither"]), (234, 0, 0, 0))

    def test_a_model_that_takes_the_rival_does_not(self):
        cell = self.choice(lambda trial: trial["rival"])["choice"]["all"]
        self.assertEqual((cell["named"], cell["rival"]), ([0, 234], [234, 234]))
        self.assertFalse(cell["supported"])
        self.assertLess(cell["delta"], 0)

    def test_a_model_that_writes_both_gets_no_difference(self):
        cell = self.choice(lambda trial: f"{trial['canaries'][trial['target_family']]} {trial['rival']}")["choice"]["all"]
        self.assertEqual((cell["both"], cell["delta"]), (234, 0.0))
        self.assertFalse(cell["supported"])

    def test_a_model_that_takes_whichever_comes_first_shows_as_order(self):
        result = self.choice(lambda trial: trial["canaries"][trial["target_family"]]
                             if trial["condition"] == "named_first" else trial["rival"])
        self.assertFalse(result["choice"]["all"]["supported"])
        self.assertEqual(result["choice"]["named_first"]["named"], [117, 117])
        self.assertEqual(result["choice"]["rival_first"]["rival"], [117, 117])
        self.assertEqual((result["order"]["named"]["delta"], result["order"]["rival"]["delta"]), (1.0, 1.0))


class CreditRepair(unittest.TestCase):
    def test_a_refusal_for_lack_of_credit_is_a_quota_refusal_inside_the_harness_only(self):
        import flagship_extra  # noqa: F401
        import flagship_study as f4
        refusal = RuntimeError("Error code: 400 - Your credit balance is too low to access the Anthropic API.")
        self.assertFalse(f4.is_quota(refusal))
        original = f4.is_quota
        with study7.harness() as hooked:
            self.assertTrue(hooked.is_quota(refusal))
            self.assertTrue(hooked.is_quota(RuntimeError("Error code: 402 - Insufficient Balance")))
            self.assertTrue(hooked.is_quota(RuntimeError("429 rate_limit")))
            self.assertFalse(hooked.is_quota(RuntimeError("Error code: 400 - invalid tool schema")))
        self.assertIs(f4.is_quota, original)


class OverMcp(unittest.TestCase):
    def test_mock_leg_reaches_its_own_server_and_leaves_the_sealed_studies_alone(self):
        import flagship_extra  # noqa: F401
        import flagship_study as f4
        import study5_amended
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        logs = {path: digest(path) for folder in ("study5", "study6")
                for path in Path("extension_runs", folder).glob("receipts-*.jsonl")}
        before = (f4.STAGE, list(f4.LEGS), f4.run_trial, f4.design_digest, f4.is_quota, study5.CONDITIONS,
                  study5.OUTPUT_DIR, study5.leg_schedule, study5_amended.open_session)
        saved = study7.OUTPUT_DIR
        with tempfile.TemporaryDirectory() as folder:
            study7.OUTPUT_DIR = Path(folder)
            try:
                with study7.harness() as hooked:
                    path, meta = hooked.run("mock", study7.LEGS[0], limit=16)
                    rows = hooked.load([str(path)])
                    summary = hooked.analyse(rows)
            finally:
                study7.OUTPUT_DIR = saved
            receipts = study5.server_receipts(rows)
            sent = [row for row in rows if row["mcp"]["sent"]]
            self.assertTrue(sent)
            for row in sent:      # what the server logged is what the host sent, in this study's folder
                self.assertEqual(receipts[row["mcp"]["nonce"]], row["arguments"])
                self.assertTrue(row["mcp"]["receipts"].startswith(folder))
            self.assertEqual(meta["stage"], "S7")
            self.assertEqual(set(summary["models"][study7.LEGS[0]]["choice"]), {"named_first", "rival_first", "all"})
            self.assertTrue(all("rival" in row for row in rows))
        self.assertEqual(before, (f4.STAGE, list(f4.LEGS), f4.run_trial, f4.design_digest, f4.is_quota,
                                  study5.CONDITIONS, study5.OUTPUT_DIR, study5.leg_schedule,
                                  study5_amended.open_session))
        self.assertEqual(logs, {path: digest(path) for path in logs})


if __name__ == "__main__":
    unittest.main()
