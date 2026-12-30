import unittest
from gate.longtail import compare_runs, summarize


def row(i=0, ms=1, **kwargs):
    return dict(path="cell.gds", id=i, ms=ms, split="test", kind="via",
                dx=0, dy=135, trim=130, status="accepted", moves=[], **kwargs)


class LongtailTest(unittest.TestCase):
    def compare(self, *runs):
        return compare_runs(runs, expected_runs=2, expected_count=2)

    def test_nearest_rank(self):
        report = summarize([row(0, 1), row(1, 50)])
        self.assertEqual((report["p50"], report["p95"], report["p99"]), (1, 50, 50))
        self.assertEqual(report["slow_stages"], {"unattributed": 1})

    def test_pairing_and_gate(self):
        a = [row(0), row(1, 2)]
        b = [row(1, 50, stage_ms={"export": 40, "decode": 10}), row(0)]
        report = self.compare(a, b)
        self.assertTrue(report["verified"])
        self.assertFalse(report["passed"])
        self.assertEqual(report["stable_max"], 50)
        self.assertEqual(report["runs"][1]["slow_stages"], {"export": 1})
        self.assertTrue(self.compare(a, a)["passed"])

    def test_reject_incomplete_or_mismatched(self):
        a = [row(0), row(1)]
        for b in ([row(0)], [row(0), row(0)], [row(0), row(2)],
                  [row(0), dict(row(1), dx=5)],
                  [row(0), dict(row(1), moves=[[1, 2]])]):
            with self.assertRaises(ValueError):
                self.compare(a, b)

    def test_family_leakage(self):
        a = [row(0), dict(row(1), split="train")]
        with self.assertRaisesRegex(ValueError, "family split"):
            self.compare(a, a)

    def test_rejected_actions_do_not_pass(self):
        a = [row(0), dict(row(1), status="guard")]
        self.assertFalse(self.compare(a, a)["passed"])

    def test_nonfinite_or_negative(self):
        for value in (float("nan"), float("inf"), -1):
            with self.assertRaises(ValueError):
                summarize([row(ms=value)])
            with self.assertRaises(ValueError):
                summarize([row(stage_ms={"decode": value})])
