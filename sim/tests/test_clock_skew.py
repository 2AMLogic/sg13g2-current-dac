"""Stimulus coverage and grading rules of the clock-to-gate skew bench."""
import unittest

from sim.clock_skew import bench, run


def fake_corner(walk, late=None, drop=None, extra=None):
    """A corner entry whose gates follow the logic: rise at 400 ps, fall at 420 ps.

    ``late`` = (gate, seconds) delays one gate, ``drop`` loses one gate's
    crossings and ``extra`` adds one crossing to a gate.
    """
    series = {f"{g}_{d}": [] for g in bench.gate_names(walk) for d in ("rise", "fall")}
    codes = [walk[0]] + walk
    groups = bench.classes(walk)
    for k in range(1, len(codes)):
        old, new = bench.enables(codes[k - 1]), bench.enables(codes[k])
        for group in groups:
            for side, sign in (("gp", 1), ("gm", -1)):
                step = (new[group] - old[group]) * sign
                if not step:
                    continue
                gate, direction = f"{side}{group}", "rise" if step > 0 else "fall"
                time = bench.edge(k + 1) + (400e-12 if step > 0 else 420e-12)
                if late and late[0] == gate:
                    time += late[1]
                if drop != gate:
                    series[f"{gate}_{direction}"].append(time)
    if extra:
        series[f"{extra}_rise"].append(bench.edge(3) + 600e-12)
    return {"status": "pass",
            "measurements": [{"name": n, "crossings": {"times": t, "truncated": False}}
                             for n, t in series.items()]}


class WalkTests(unittest.TestCase):
    def test_walks_and_classes_cover_the_368_changes(self):
        walks = bench.walks()
        measured = {p for w in walks.values() for p in zip(w, w[1:])}
        self.assertEqual(len(bench.REQUIRED), 368)
        self.assertEqual(len([v for v in bench.LOW_BITS if v in measured]), 240)
        classes = {run.switch_class(*v) for v in measured}
        self.assertTrue(all(run.switch_class(*v) in classes for v in bench.REQUIRED))

    def test_merged_groups_keep_every_group_and_unit_load(self):
        for walk in bench.walks().values():
            groups = bench.classes(walk)
            self.assertEqual(sorted(sum(groups.values(), [])), list(range(67)))
            self.assertEqual(sum(bench.WEIGHTS[g] * len(m) for g, m in groups.items()), 1023)
            for g, members in groups.items():
                for code in walk:
                    self.assertEqual({bench.enables(code)[m] for m in members},
                                     {bench.enables(code)[g]})


class GradeTests(unittest.TestCase):
    def grade(self, **fault):
        walks = bench.walks()
        corners = {n: fake_corner(w, **fault) for n, w in walks.items()}
        return run.grade_point(walks, corners)

    def test_clean_point_passes(self):
        result = self.grade()
        self.assertEqual((result["verdict"], result["problems"]), ("PASS", []))
        self.assertEqual(result["direct"] + result["bounded"], 368)
        self.assertAlmostEqual(result["worst_skew"], 20e-12, delta=1e-15)

    def test_over_limit_skew_fails_and_names_the_gate(self):
        result = self.grade(late=("gm63", 150e-12))
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["latest_gate"], "gm63")

    def test_missing_or_spurious_crossing_is_an_error(self):
        self.assertEqual(self.grade(drop="gp63")["verdict"], "ERROR")
        self.assertEqual(self.grade(extra="gp63")["verdict"], "ERROR")

    def test_missing_point_is_an_error(self):
        self.assertEqual(run.grade_point(bench.walks(), {})["verdict"], "ERROR")


if __name__ == "__main__":
    unittest.main()
