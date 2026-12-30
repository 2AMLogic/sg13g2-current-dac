"""Grid accounting and result reconciliation for the DR-0001 supply probes."""

import unittest

from sim.supply_probe import probe


class SupplyProbeTest(unittest.TestCase):
    def setUp(self):
        self.grid = probe.load_grid()

    def test_requested_coverage(self):
        dc, tran = probe.dc_cases(self.grid), probe.tran_cases(self.grid)
        for family in ("lv", "hv"):
            points = sum(c["family"] == family for c in dc) * self.grid["dc"]["output_points"]
            self.assertEqual(points, 4185)
            self.assertEqual(sum(c["family"] == family for c in tran), 90)
        ids = [c["id"] for c in dc + tran]
        self.assertEqual(len(ids), len(set(ids)))
        for case in dc + tran:
            probe.compose(case, self.grid)  # raises on an unfilled token

    def test_missing_failed_duplicate_and_unexpected_results(self):
        cases = probe.tran_cases(self.grid)[:3]
        ids = [c["id"] for c in cases]
        units = [{"id": ids[0], "status": "error"},
                 {"id": ids[1], "status": "pass"}, {"id": ids[1], "status": "pass"},
                 {"id": "stray", "status": "pass"}]
        dc, tran, failed = probe.reconcile(cases, units, lambda _: "", self.grid)
        self.assertEqual((dc, tran), ([], []))
        self.assertEqual({f["id"] for f in failed}, {*ids, "stray"})

    def test_truncated_logs_are_not_results(self):
        for case in (probe.dc_cases(self.grid)[0], probe.tran_cases(self.grid)[0]):
            _, _, failed = probe.reconcile(
                [case], [{"id": case["id"], "status": "pass"}], lambda _: "BIAS\n", self.grid)
            self.assertEqual(len(failed), 1)


if __name__ == "__main__":
    unittest.main()
