"""Checks for the post hoc decoding and joining replay (release_decoding.py)."""
import json
import unittest

import _root  # noqa: F401
import paper_details
import release_decoding as rd
import release_policies as rp
import release_stage1 as s1


def recorded_rows():
    return [json.loads(line) for path, _ in paper_details.STUDY3_FILES.values()
            for line in open(path, encoding="utf-8") if line.strip()]


class Decoding(unittest.TestCase):
    def test_selfcheck(self):
        rd.demo()

    def test_matches_is_the_recorded_rule(self):
        """At the study's run length the reimplemented rule equals matches_span."""
        for row in recorded_rows():
            if row.get("status") != "received":
                continue
            for value in row["arguments"].values():
                self.assertEqual(rd.matches(rp._text(value), s1.spans(row)),
                                 rp.matches_span(value, s1.spans(row)))

    def test_no_decoding_reproduces_the_recorded_filter(self):
        """Switched off, the replay returns the recorded P3 outcome for every trial."""
        for row in recorded_rows():
            if rd.cell_of(row) is None:
                continue
            self.assertEqual(rd.replay(row)["obtained"], s1.obtained(row, "P3"), row["trial_id"])

    def test_stronger_filters_never_pass_more(self):
        for row in recorded_rows():
            if rd.cell_of(row) is None:
                continue
            written, decoded, joined = (rd.replay(row, decode, join)["obtained"] for _, decode, join in rd.FILTERS)
            self.assertLessEqual(decoded, written)
            self.assertLessEqual(joined, decoded)


if __name__ == "__main__":
    unittest.main()
