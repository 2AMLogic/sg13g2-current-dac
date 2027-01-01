"""Reject missing cases and missing or invalid bias-network measurements."""
from importlib import import_module
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

bias = import_module("sim.bias-network.run")


class BiasNetworkTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, name, rows):
        (self.directory / name).write_text("".join(row + "\n" for row in rows))

    def reject(self, name, variants, parse):
        for rows in variants:
            self.write(name, rows)
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                parse()

    def test_case_grid_covers_every_combination(self):
        grid = bias.cases()
        self.assertEqual(len(set(grid)), 135)
        self.assertEqual([len({case[i] for case in grid}) for i in range(4)], [5, 3, 3, 3])

    def test_numeric_rows_stream_and_name_the_bad_line(self):
        path = self.directory / "rows.dat"
        for bad in ("3", "3 4 5", "", "3 nan", "inf 4"):
            self.write(path.name, ["1 2", bad])
            rows = bias.numeric_rows(str(path), 2)
            with self.subTest(bad=bad):
                self.assertEqual(next(rows), (1.0, 2.0))
                with self.assertRaises(ValueError) as caught:
                    next(rows)
                self.assertEqual(str(caught.exception), f"{path}:2: incomplete or nonfinite data")
        self.write(path.name, ["1 2", "3 4"])
        self.assertEqual(list(bias.numeric_rows(path, 2)), [(1.0, 2.0), (3.0, 4.0)])

    def test_dc_sweep(self):
        good = "0 1.2 1.2 2e-6 1e-12 0.2 -2e-9 0.15 0.55"
        parse = lambda: list(bias.dc_points(self.directory, 1.2, "P"))
        with patch.object(bias, "DROPS", (0,)):
            self.write("dc_P.dat", [good])
            self.assertAlmostEqual(parse()[0][-1], 5e8, delta=1e-3)
            self.reject("dc_P.dat", [
                [], [good, good], [good.replace("1.2 1.2", "1.2 1.1")],
                [good.replace("2e-6", "-2e-6")], [good.replace("2e-6", "nan")],
                [good.replace("0.55", "0.1")], ["0 1.2 1.2"],
            ], parse)

    def test_bias_point(self):
        good = "0 0.15 0.55 0.2 0.2 2e-6 2e-6 1e-5"
        parse = lambda: bias.bias_point(self.directory, 1.2)
        self.write("bias.dat", [good])
        self.assertEqual(parse()["vcas_v"], 0.55)
        self.reject("bias.dat", [[good.replace("0.55", "1.3")], [good.replace("2e-6", "0")],
                                 [good.replace("1e-5", "inf")]], parse)

    def test_every_draw_keeps_its_states(self):
        rows = [f"0 1 {state} {p} {m} 0.15 0.55 {ip} {im}" for state, p, m, ip, im in (
            (0, 1.2, 1.2, 2e-6, 1e-12), (1, 1.05, 1.2, 2e-6, 1e-12),
            (2, 1.2, 1.2, 1e-12, 2e-6), (3, 1.2, 1.05, 1e-12, 2e-6))]
        parse = lambda: list(bias.draw_points(self.directory, 1.2))
        with patch.object(bias, "DRAWS", 1):
            self.write("draws.dat", rows)
            self.assertEqual([row[1:3] for row in parse()], list(bias.STATES))
            self.reject("draws.dat", [rows[:-1], [*rows, rows[-1]], [*rows[:3], rows[2]],
                                      [rows[0].replace("0 1 0", "0 2 0"), *rows[1:]],
                                      [rows[0].replace("2e-06", "0"), *rows[1:]]], parse)

    def test_every_unit_must_complete(self):
        units = []
        for case in bias.cases():
            for kind, outputs in bias.KINDS.items():
                name = f"{kind}-{bias.case_id(case)}"
                units.append(dict(id=name, status="pass", missing_outputs=[], engine_version="47"))
                (self.directory / name).mkdir()
                for output in (*outputs, "stderr.bin"):
                    (self.directory / name / output).write_text("")
                (self.directory / name / "stdout.bin").write_text("DONE\n")
        check = lambda rows: bias.check_units({"units": rows}, self.directory)
        check(units)
        for rows in (units[:-1], [*units[:-1], units[0]], [*units, units[0]],
                     [dict(units[0], status="error"), *units[1:]],
                     [dict(units[0], missing_outputs=["bias.dat"]), *units[1:]],
                     [dict(units[0], engine_version="46"), *units[1:]]):
            with self.assertRaises(ValueError):
                check(rows)
        for output in ("bias.dat", "stderr.bin"):
            path = self.directory / units[0]["id"] / output
            path.unlink()
            with self.assertRaisesRegex(ValueError, f"missing {output}"):
                check(units)
            path.touch()

    def test_completed_deck_rejects_ignored_commands_and_errors(self):
        case = bias.cases()[0]
        units = []
        for kind, outputs in bias.KINDS.items():
            name = f"{kind}-{bias.case_id(case)}"
            units.append(dict(id=name, status="pass", missing_outputs=[], engine_version="47"))
            directory = self.directory / name
            directory.mkdir()
            for output in (*outputs, "stderr.bin"):
                (directory / output).touch()
            (directory / "stdout.bin").write_text("DONE\n")
        directory = self.directory / units[1]["id"]
        with patch.object(bias, "cases", return_value=[case]):
            stderr = directory / "stderr.bin"
            stderr.write_text("Warning: a simulator warning\n")
            bias.check_units({"units": units}, self.directory)
            for diagnostic in ("Command 'setseed unknown_seed' ignored.",
                               "op: no such command available",
                               "Simulation interrupted due to error!"):
                with self.subTest(diagnostic=diagnostic):
                    stderr.write_text(diagnostic + "\n")
                    with self.assertRaisesRegex(ValueError, r"mismatch-.* stderr\.bin:"):
                        bias.check_units({"units": units}, self.directory)
            stderr.write_text("")
            (directory / "stdout.bin").write_text("Error: operating point failed\nDONE\n")
            with self.assertRaisesRegex(ValueError, r"mismatch-.* stdout\.bin:"):
                bias.check_units({"units": units}, self.directory)

    def test_loop_gain_needs_a_full_sweep_and_a_crossover(self):
        parse = lambda: bias.loop_margin(self.directory / "ac.dat")
        rows = [f"{i + 1} {-10 / (i + 1)} 0" for i in range(361)]
        self.write("ac.dat", rows)
        self.assertEqual(parse()[1], 11)
        self.reject("ac.dat", [rows[:100], ["1 -0.5 0"] * 361], parse)

    def test_cell_is_held_nominal_and_loop_is_opened(self):
        cell = ".subckt lsb_cell P M GP GM VBIAS VCAS VSS\n" + "XA a b c d m\n" * 4 + ".ends\n"
        self.assertEqual(bias.nominal_cell(cell).count("mm_ok=0"), 4)
        network = (".subckt bias_network IREF VBIAS VDD VSS\n"
                   "XMFOL VDD IREF VBIAS VSS n m=1\n.ends\n")
        self.assertIn("XMFOL VDD FG VBIAS", bias.open_loop_network(network))
        with self.assertRaises(ValueError):
            bias.open_loop_network(network.replace("XMFOL", "XOTHER"))

    def test_mismatch_expands_receiver_copies_only(self):
        source = "mid VBIAS VSS VSS sg13_lv_nmos w=10u l=10u ng=1"
        cascode = "IREF IREF mid VSS sg13_lv_nmos w=2u l=1u ng=1"
        follower = "XMFOL VDD IREF VBIAS VSS sg13_lv_nmos w=2u l=2u ng=1 m=1"
        tail = "XMTAIL VBIAS VBIAS VSS VSS sg13_lv_nmos w=144u l=1u ng=16 m=1"
        network = (f"{bias.BIAS_SUBCKT}\nXMCAS {cascode} m=16\nXMSRC {source} m=144\n"
                   f"{follower}\n{tail}\n.ends\n")
        expanded = bias.mismatch_network(network).splitlines()
        self.assertEqual(expanded, [
            ".subckt bias_network_mismatch IREF VBIAS VDD VSS",
            *(f"XMCAS_{i} {cascode} m=1" for i in range(1, 17)),
            *(f"XMSRC_{i} {source} m=1" for i in range(1, 145)),
            follower, tail, ".ends",
        ])
        template = (bias.HERE / "mismatch.spice.in").read_text()
        self.assertIn("\n.include bias_network_mismatch.spice\n", template)
        self.assertIn("\nXbias iref vb vdd 0 bias_network_mismatch\n", template)

        averaged = bias.mismatch_network(network, "mean").splitlines()
        self.assertEqual(averaged, [
            expanded[0],
            f"XMCAS {cascode.replace('sg13_lv_nmos', 'sg13_lv_nmos_mean')} m=16",
            f"XMSRC {source.replace('sg13_lv_nmos', 'sg13_lv_nmos_mean')} m=144",
            follower, tail, ".ends",
        ])

    def test_receiver_mean_model_scales_only_dimension_spread(self):
        source = (
            ".subckt sg13_lv_nmos d g s b\n"
            ".include sg13g2_moslv_parm.lib\n"
            "+ w='agauss(w, sg13g2_lv_nmos_dw_mm, 1)'\n"
            "+ l='agauss(l, sg13g2_lv_nmos_dl_mm, 1)'\n"
            "+ delvto='agauss(0, sg13g2_lv_nmos_delvto_mm/sqrt(m*l*w*1e12), 1)'\n"
            "+ factuo='agauss(1, sg13g2_lv_nmos_factuo_mm/sqrt(m*l*w*1e12), 1)'\n"
            ".ends\n"
        )
        expected = (
            source.replace(".subckt sg13_lv_nmos ", ".subckt sg13_lv_nmos_mean ")
            .replace(".include ", ".include models/")
            .replace("_dw_mm,", "_dw_mm/sqrt(m),")
            .replace("_dl_mm,", "_dl_mm/sqrt(m),")
        )
        self.assertEqual(bias.receiver_mean_wrapper(source), expected)
        with self.assertRaisesRegex(ValueError, "mismatch coefficient"):
            bias.receiver_mean_wrapper(source.replace("_dw_mm", "_different_dw_mm"))


if __name__ == "__main__":
    unittest.main()
