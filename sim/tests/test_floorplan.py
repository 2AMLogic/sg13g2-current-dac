"""Consistency of the macro floorplan estimate in layout/floorplan.py."""
import importlib.util
import itertools
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("floorplan", ROOT / "layout/floorplan.py")
fp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fp)


def overlaps(a, b):
    return (min(a[2], b[2]) - max(a[0], b[0]) > 1e-9 and
            min(a[3], b[3]) - max(a[1], b[1]) > 1e-9)


class FloorplanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = fp.accounting()

    def test_device_sizes_match_schematic(self):
        text = (ROOT / "design/lsb_cell.sch").read_text()
        found = {name: (float(w), float(l), int(m)) for name, w, l, m in re.findall(
            r"name=(\w+) w=([\d.]+)u l=([\d.]+)u ng=1 m=(\d+)", text)}
        self.assertEqual(found, {"MSRC": fp.MSRC, "MCAS": fp.MCAS,
                                 "MSWP": fp.MSW, "MSWM": fp.MSW})

    def test_committed_accounting_is_current(self):
        committed = json.loads((ROOT / "layout/floorplan.json").read_text())
        self.assertEqual(committed, json.loads(json.dumps(self.report)))
        self.assertEqual((ROOT / "layout/floorplan.svg").read_text(), fp.svg())

    def test_footprint_stays_inside_pitch_and_reaches_a_tie(self):
        for layer, x0, y0, x1, y1 in fp.unit_shapes():
            if layer in ("Activ", "GatPoly"):
                self.assertTrue(0 <= x0 < x1 <= fp.UNIT_PITCH[0], (layer, x0, x1))
                self.assertTrue(0 <= y0 < y1 <= fp.UNIT_PITCH[1], (layer, y0, y1))
        # Ties repeat every horizontal pitch; the worst point is between two.
        far = max(min(x - 0.60, fp.UNIT_PITCH[0] + 0.30 - x)
                  for _, x0, _, x1, _ in fp.unit_shapes() if x0 >= 1
                  for x in (x0, x1, (x0 + x1) / 2))
        self.assertLessEqual(far, fp.RULES["LU.b"])

    def test_sites_and_periphery_do_not_collide(self):
        width, height = self.report["macro_um"]
        units = []
        for row, col in itertools.product(range(32), repeat=2):
            x, y = fp.unit_origin(row, col)
            units.append((x, y, x + fp.UNIT_PITCH[0], y + fp.UNIT_PITCH[1]))
        self.assertEqual(len(set(units)), 1024)
        blocks = [(x, y, x + w, y + h) for _, x, y, w, h, _ in fp.periphery()]
        m = fp.MATCHING
        for a, b in itertools.combinations(blocks, 2):
            self.assertFalse(overlaps(a, b), (a, b))
        for block in blocks:
            self.assertGreaterEqual(min(block[0], block[1]), fp.RING)
            self.assertLessEqual(block[2], width - fp.RING)
            self.assertLessEqual(block[3], height - fp.RING)
            for u in units:
                self.assertFalse(overlaps(block, (u[0] - m, u[1] - m, u[2] + m, u[3] + m)))

    def test_mirrored_sites_stay_point_symmetric(self):
        width, height = self.report["macro_um"]
        for site in range(1024):
            x, y = fp.unit_origin(*divmod(site, 32))
            mx, my = fp.unit_origin(*divmod(1023 - site, 32))
            self.assertAlmostEqual(x + mx + fp.UNIT_PITCH[0], width)
            self.assertAlmostEqual(y + my + fp.UNIT_PITCH[1], height)

    def test_area_and_density_figures(self):
        r = self.report
        width, height = r["macro_um"]
        self.assertAlmostEqual(sum(v for k, v in r["area_mm2"].items() if k != "macro"),
                               r["area_mm2"]["macro"], places=3)
        self.assertAlmostEqual(width * height / 1e6, r["area_mm2"]["macro"], places=4)
        self.assertLessEqual(r["area_mm2"]["macro"], fp.AREA_LIMIT_MM2)
        self.assertLessEqual(r["activ"]["max_800um_window"], fp.ACTIV_WINDOW_MAX)

    def test_unbroken_array_violates_the_window_rule(self):
        self.assertGreater(fp.uniform_array_density(), fp.ACTIV_WINDOW_MAX)


if __name__ == "__main__":
    unittest.main()
