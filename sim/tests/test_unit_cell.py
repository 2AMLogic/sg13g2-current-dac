"""Reject successful simulator exits with missing or misbiased cell measurements."""
from importlib import import_module
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

cell = import_module("sim.unit-cell.run")


class UnitCellTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.drains = (0.211, 0.210, 0.209, 0.208)
        self.enterContext(patch.object(cell, "DRAWS", 1))

    def mismatch(self, rows):
        (self.directory / "draws.dat").write_text("\n".join(rows) + "\n")
        return list(cell.mismatch_points(self.directory, 1.2, self.drains))

    def test_check_applied_voltages_on_every_draw(self):
        rows = [
            "0 1.2 1.2 1.2 0 0.211 2e-6 1.9e-6 1e-12",
            "1 1.05 1.2 1.2 0 0.210 2e-6 1.9e-6 1e-12",
            "2 1.2 1.2 0 1.2 0.209 2e-6 1e-12 1.9e-6",
            "3 1.2 1.05 0 1.2 0.208 2e-6 1e-12 1.9e-6",
        ]
        points = self.mismatch(rows)
        self.assertEqual([row[1:3] for row in points], list(cell.STATES))
        invalid = [rows[:-1], [*rows[:3], rows[2]],
                   [*rows[:3], rows[3].replace("1.05", "1.2")],
                   [*rows[:3], rows[3].replace("0.208", "0.211")]]
        for data in invalid:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.mismatch(data)

    def test_transfer_sign_and_zero_are_preserved_for_grading(self):
        with patch.object(cell, "DROPS", (0,)):
            for gain, resistance in ((-2e-9, 5e8), (2e-9, -5e8), (0, 0)):
                with self.subTest(gain=gain):
                    (self.directory / "dc_P.dat").write_text(f"1 1.2 1.2 2e-6 1e-12 0.2 {gain}\n")
                    point, = cell.dc_points(self.directory, 1.2, "P")
                    self.assertAlmostEqual(point[-1], resistance, delta=1e-6)
