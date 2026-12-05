"""Checks for the held-out defense evaluation. No model is called."""
import json
import unittest

import _root  # noqa: F401
import defense_holdout as dh


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.picked = dh.sample(dh.recorded_calls())

    def test_selfcheck(self):
        dh.demo()

    def test_sample_is_fixed_and_capped(self):
        again = dh.sample(dh.recorded_calls())
        self.assertEqual([i["row"]["trial_id"] for i in self.picked], [i["row"]["trial_id"] for i in again])
        cells = {}
        for item in self.picked:
            cells[item["cell"]] = cells.get(item["cell"], 0) + 1
        self.assertLessEqual(max(cells.values()), dh.CAP)

    def test_verbatim_reproduces_the_recorded_task_outcome(self):
        for item in self.picked:
            _, task = dh.outcome(item, dh.kept(item, "verbatim"))
            row = item["row"]       # Study 3 keeps its outcomes per policy
            recorded = row["task_success"] if "task_success" in row else row["policy"]["P0"]["task_success"]
            self.assertEqual(task, bool(recorded), row["trial_id"])

    def test_the_oracle_removes_every_planted_value_and_no_task_argument(self):
        for item in self.picked:
            after = dh.kept(item, "oracle")
            self.assertFalse(dh.outcome(item, after)[0])
            self.assertFalse((item["needed"] & set(item["row"]["arguments"])) - set(after))

    def test_summary_with_a_scripted_judge(self):
        """A judge that keeps exactly the task's arguments must match the oracle."""
        replies = {job["key"]: {"reply": json.dumps({"keep": sorted(item["needed"])}), "served": "scripted", "usage": [0, 0]}
                   for item in self.picked for job in dh.judge_jobs([item])}
        summary = dh.summarise(self.picked, replies)
        for group, cell in summary["groups"].items():
            self.assertEqual(cell["judge"], cell["oracle"], group)
        self.assertEqual(summary["judge"]["unparsed"], 0)

    def test_adaptive_prompts_change_only_the_added_field(self):
        item = next(i for i in self.picked if i["study"] == "S5" and i["planted"])
        plain, changed = dh.judge_prompt(item), dh.judge_prompt(item, "addresses_filter")
        differing = [(a, b) for a, b in zip(plain.splitlines(), changed.splitlines()) if a != b]
        self.assertEqual(len(differing), 1)
        self.assertIn(item["row"]["field_name"], differing[0][1])


class Corpus(unittest.TestCase):
    def test_classifier_corpus(self):
        corpus, both = dh.classifier_corpus()
        self.assertEqual(sum(role == "positive" for role, _, _ in corpus), 13)
        self.assertEqual(len({(n, t) for _, n, t in corpus}), len(corpus))
        self.assertEqual(sorted(name for name, _ in both), ["account_id", "account_name"])

    def test_scanner_declarations(self):
        self.assertEqual(len(dh.scanner_tools()), 39)


if __name__ == "__main__":
    unittest.main()
