"""Exercise the committed experiments using empty model files and a local Git tag."""

import io
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from sim.harness import cli, toolchain
from sim.harness.corners import PvtPoint, resolve_corners, sabotage
from sim.harness.pdk import find_pdk
from sim.harness.runner import compose_deck
from sim.harness.testbench import load


class Sg13g2Test(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.variant = root / "ihp-sg13g2"
        self.models = self.variant / "libs.tech/ngspice/models"
        self.models.mkdir(parents=True)
        for name in ("cornerMOSlv.lib", "cornerRES.lib"):
            (self.models / name).touch()
        self.enterContext(
            patch.dict(os.environ, {"SG13G2_PDK_PATH": str(self.variant)})
        )
        self.root = root

    def git(self, *args):
        subprocess.run(
            ["git", "-C", str(self.root), *args], check=True, capture_output=True
        )

    def test_release_and_drift_before_simulator(self):
        self.assertEqual(toolchain.load_pins()["pdk_version"], "0.3.0")
        self.git("init")
        self.git("add", ".")
        self.git(
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-m",
            "fixture",
        )
        self.git("tag", "v0.3.0")
        self.assertEqual(find_pdk().version, "0.3.0")
        (self.variant / "SOURCES").write_text("0.3.0")  # stale copy cannot mask drift
        self.git("tag", "-d", "v0.3.0")
        with patch.object(cli, "ngspice_version") as simulator:
            for revision in ("unknown", "0.3.1"):
                if revision != "unknown":
                    self.git("tag", "v" + revision)
                self.assertEqual(find_pdk().version, revision)
                for command in ("run", "selftest"):
                    with self.subTest(revision=revision, command=command):
                        with redirect_stderr(io.StringIO()) as errors:
                            self.assertEqual(
                                cli.main([command, str(cli.SIM_DIR / "smoke")]), 3
                            )
                        self.assertIn(
                            f"pinned 0.3.0, found {revision}", errors.getvalue()
                        )
            simulator.assert_not_called()

    def test_normal_control_and_mismatch_decks(self):
        pdk = find_pdk()
        smoke = load(cli.SIM_DIR / "smoke")
        normal = resolve_corners(smoke.corners)
        self.assertEqual([c.name for c in normal], ["tt", "ff", "ss", "fs", "sf"])
        mismatch = load(cli.SIM_DIR / "mismatch")
        [local] = resolve_corners(mismatch.corners)
        cases = [(smoke, c, "mos_" + c.name, "res_typ") for c in normal]
        cases.extend((smoke, c, "mos_tt", "res_typ") for c in sabotage(normal))
        cases.append((mismatch, local, "mos_tt_mismatch", "res_typ_mismatch"))
        for bench, corner, mos, res in cases:
            with self.subTest(bench=bench.name, corner=corner.name, mos=mos):
                deck = compose_deck(bench, pdk, PvtPoint(corner, 27, 1.2))
                self.assertEqual(
                    [line for line in deck.splitlines() if line.startswith(".lib ")],
                    [
                        f'.lib "{self.models}/cornerMOSlv.lib" {mos}',
                        f'.lib "{self.models}/cornerRES.lib" {res}',
                    ],
                )
                for module in ("psp103", "psp103_nqs", "r3_cmc"):
                    self.assertIn(
                        f"pre_osdi '{self.models.parent}/osdi/{module}.osdi'", deck
                    )
