"""Circuit, stimulus and grading regressions for pre-layout clock skew."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sim.clock_skew import bench, run


def fake_corner(walk, late=None, drop=None, extra=None, missing=None, wrong_d=False, gaps=None,
                drop_clock=None):
    """A capture and launch trace with nominal 20 ps gate skew."""
    events = {g: [] for g in bench.gate_names()}
    events.update({f"d{g}": [] for g in bench.GROUPS})
    events["ck"] = []
    codes = [walk[0], *walk]
    for k, code in enumerate(codes):
        events["ck"].append((bench.edge(k) + 200e-12, "rise"))
        if not k:
            continue
        old, new = bench.enables(codes[k - 1]), bench.enables(code)
        for group in bench.GROUPS:
            step = new[group] - old[group]
            if not step:
                continue
            dtime = bench.edge(k) - 400e-12
            if wrong_d and group == 0 and k == 2:
                dtime += 1e-9
            events[f"d{group}"].append((dtime, "rise" if step > 0 else "fall"))
            for side, direction in (("gp", step), ("gm", -step)):
                gate = f"{side}{group}"
                time = bench.edge(k + 1) + (400e-12 if direction > 0 else 420e-12)
                if late and late[0] == gate:
                    time += late[1]
                if drop != gate:
                    events[gate].append((time, "rise" if direction > 0 else "fall"))
    if extra:
        events[extra].extend(((bench.edge(2) + 600e-12, "rise"),
                              (bench.edge(2) + 800e-12, "fall")))
    events["ck"].append((bench.edge(len(codes)) + 200e-12, "rise"))  # final driver launch
    if drop_clock is not None:
        del events["ck"][drop_clock]
    measurements = []
    for name, crossings in events.items():
        if name == missing:
            continue
        if name.startswith(("gp", "gm")):
            points = [{"time": t, "max_gap": (gaps or {}).get(name, 4e-12)}
                      for t, _ in sorted(crossings)]
            measurements.append({"name": f"bracket_{name}", "status": "pass",
                                 "step_resolution": {"count": len(points), "truncated": False,
                                                     "crossings": points}})
        times, edges = zip(*sorted(crossings)) if crossings else ((), ())
        measurements.append({"name": name, "crossings": {
            "times": list(times), "edges": list(edges), "truncated": False}})
    return {"status": "pass", "measurements": measurements}


class BenchTests(unittest.TestCase):
    def test_walks_directly_cover_all_368_required_changes(self):
        measured = {pair for w in bench.walks().values() for pair in zip(w, w[1:])}
        self.assertEqual(len(set(bench.REQUIRED)), 368)
        self.assertFalse(set(bench.REQUIRED) - measured)

    def test_generated_pins_exercise_setup_and_hold_for_complementary_codes(self):
        stimulus = bench.stimulus([0, 1023, 0])
        pulses = re.findall(r"Vd\d+_u .*? PWL\(\n(.*?)\)", stimulus, re.S)
        self.assertEqual(len(pulses), 10)
        for pulse in pulses:
            points = [(float(t), int(v)) for t, v in re.findall(r"([\d.]+)n ([01])", pulse)]
            # walk[0] is repeated for initialization. Edge 2 captures 1023
            # and edge 3 captures 0, so every bit must cross at both boundaries.
            for capture, setup_levels, hold_levels in ((2, [0, 1], [1, 0]),
                                                        (3, [1, 0], [0, 1])):
                for boundary, levels in ((bench.edge(capture) - bench.SETUP, setup_levels),
                                         (bench.edge(capture) + bench.HOLD, hold_levels)):
                    center = boundary * 1e9
                    self.assertEqual([(round(t - center, 4), v) for t, v in points
                                      if abs(t - center) < 0.1],
                                     [(-0.05, levels[0]), (0.05, levels[1])])

    def test_deck_keeps_actual_decoder_fanout_and_one_driver_per_group(self):
        cells = bench.mapped_cells()
        library = {}
        for cell, pins in cells:
            library.setdefault(cell, (list(pins) + ["VDD", "VSS"], ""))
        devices = {"clk_buffer": "", "switch_driver": "", "bias_network": "",
                   "lsb_cell": "XMunit out GP VSS VSS sg13_lv_nmos w=1u m=1"}
        with patch.object(bench, "stdcell_subckts", return_value=library):
            deck = bench.testbench([0, 1023, 0], devices, None)
        for i, (cell, pins) in enumerate(cells):
            nodes = [bench.macro_net(pins[p]) for p in library[cell][0][:-2]]
            self.assertIn(f"Xdec{i} {' '.join(nodes)} vdd 0 {cell}\n", deck)
        self.assertEqual(sum(line.startswith("Xdrv") for line in deck.splitlines()), 67)
        self.assertEqual(sum(bench.WEIGHTS), 1023)
        for g, weight in enumerate(bench.WEIGHTS):
            self.assertIn(f"Xc{g} p m gp{g} gm{g} vbias iref 0 cells{weight}\n", deck)

    def test_output_pmos_uses_supported_parallel_devices(self):
        schematic = (bench.ROOT / "design/switch_driver.sch").read_text()
        for name in ("MP2P", "MN2P"):
            width, count = re.search(rf"name={name} w=([\d.]+)u .*?m=(\d+)", schematic).groups()
            self.assertLessEqual(float(width), 10)
            self.assertEqual(float(width) * int(count), 15)


    def test_batch_jobs_stay_within_the_fleet_ceiling(self):
        self.assertLessEqual(run.BATCH["job_timeout_s"], 3600)
        self.assertEqual(run.BATCH["max_units_per_job"], 1)


class GradeTests(unittest.TestCase):
    def grade(self, **fault):
        walks = bench.walks()
        corners = {n: fake_corner(w, **fault) for n, w in walks.items()}
        return run.grade_point(walks, corners)

    def test_clean_point_passes(self):
        result = self.grade()
        self.assertEqual((result["verdict"], result["problems"]), ("PASS", []))
        self.assertEqual(result["direct"], 368)
        self.assertAlmostEqual(result["worst_skew"], 20e-12, delta=1e-15)
        self.assertAlmostEqual(result["upper"], 24e-12, delta=1e-15)
        self.assertAlmostEqual(result["d_margin"], 600e-12, delta=1e-15)

    def test_over_limit_skew_fails_and_names_the_gate(self):
        result = self.grade(late=("gm63", 150e-12))
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["latest_gate"], "gm63")

    def test_sampling_uncertainty_can_change_both_limiting_gates_and_verdict(self):
        result = self.grade(gaps={"gp60": 90e-12, "gm60": 90e-12})
        self.assertAlmostEqual(result["worst_skew"], 20e-12, delta=1e-15)
        self.assertAlmostEqual(result["upper"], 110e-12, delta=1e-15)
        self.assertEqual({result["bound_first"], result["bound_last"]}, {"gp60", "gm60"})
        self.assertEqual(result["verdict"], "ERROR")

    def test_bound_uses_sample_midpoints_even_for_off_center_interpolations(self):
        walk = [0, 1023, 0]
        corner = fake_corner(walk)
        by_name = {m["name"]: m for m in corner["measurements"]}
        for gate in bench.gate_names():
            series = by_name[f"bracket_{gate}"]["step_resolution"]["crossings"]
            for bracket, edge in zip(series, by_name[gate]["crossings"]["edges"]):
                bracket["time"] += -1.5e-12 if edge == "rise" else 1.5e-12
        rows, _, problems = run.score_unit(walk, corner)
        self.assertFalse(problems)
        for row in rows:
            self.assertAlmostEqual(run.skew(row["times"]), 20e-12, delta=1e-15)
            self.assertAlmostEqual(row["upper"], 27e-12, delta=1e-15)

    def test_invalid_or_absent_resolution_cannot_qualify(self):
        walk = [0, 1023, 0]
        for fault in ("legacy", "missing", "negative", "infinite", "truncated", "miscounted", "wrong_bracket"):
            with self.subTest(fault=fault):
                corner = fake_corner(walk)
                item = next(m for m in corner["measurements"] if m["name"] == "bracket_gm66")
                series = item["step_resolution"]
                if fault == "legacy":
                    item.pop("step_resolution")
                    item["crossings"] = {"times": [], "edges": [], "truncated": False}
                elif fault == "missing":
                    del series["crossings"][0]["max_gap"]
                elif fault == "negative":
                    series["crossings"][0]["max_gap"] = -1
                elif fault == "infinite":
                    series["crossings"][0]["max_gap"] = float("inf")
                elif fault == "truncated":
                    series["truncated"] = True
                elif fault == "miscounted":
                    series["count"] += 1
                else:
                    series["crossings"][0]["time"] += 30e-12
                self.assertTrue(run.score_unit(walk, corner)[2])

    def test_missing_or_spurious_gate_crossing_is_an_error(self):
        self.assertEqual(self.grade(drop="gp63")["verdict"], "ERROR")
        self.assertEqual(self.grade(extra="gp63")["verdict"], "ERROR")

    def test_missing_d_measurement_or_wrong_capture_is_an_error(self):
        for fault in ({"missing": "d62"}, {"wrong_d": True}):
            with self.subTest(fault=fault):
                result = self.grade(**fault)
                self.assertEqual(result["verdict"], "ERROR")
                self.assertEqual(result["direct"], 368)
                self.assertTrue(any("d62" in p or "wrong level" in p for p in result["problems"]))

    def test_every_launch_window_needs_a_buffered_clock_edge(self):
        walk = [0, 1023, 0]
        # Window 4 launches the last gate change, after the last capture.
        for window in range(len(walk) + 2):
            with self.subTest(window=window):
                problems = run.score_unit(walk, fake_corner(walk, drop_clock=window))[2]
                self.assertIn(f"ck: expected one buffered rising edge in window {window}", problems)
        self.assertEqual(self.grade(drop_clock=-1)["verdict"], "ERROR")

    def test_missing_walk_is_an_error(self):
        walks = bench.walks()
        corners = {n: fake_corner(w) for n, w in walks.items() if n != "carries_2"}
        result = run.grade_point(walks, corners)
        self.assertEqual(result["verdict"], "ERROR")
        self.assertLess(result["direct"], 368)


class EvidenceTests(unittest.TestCase):
    point = ("mos_ss", 27, 1.08)

    def model_closure(self, files, section=None):
        return [[{"library": "models.lib", "name": "cornerMOSlv.lib",
                  "section": section or self.point[0], "files": files}]]

    def batch_evidence(self, netlist, deck, walk):
        process, temperature, rail = self.point
        corner = fake_corner(walk) | {"process": process, "temperature_c": temperature,
                                      "supply_v": {"vdd": rail}, "job_id": "A"}
        request = {
            "netlist": netlist,
            "corners": {"process": [process], "temperature_c": [temperature],
                        "supply_v": {"vdd": [rail]}},
            "measurements": bench.measurements(),
            "analysis": {"kind": "tran", "args": f"10p {bench.tstop(walk) * 1e9:.1f}n 0 100p"},
        }
        sha = run.digest(deck)
        receipt = {"job_id": "A", "netlist_closure_verified_by": "worker",
                   "runner_model_library_closure": self.model_closure(run.MODEL_DEPENDENCY_SHA256),
                   "runner_model_library_closure_status": "observed",
                   "runner_netlist_closure": [{"sha256": sha}],
                   "runner_models_lib_sha256": run.MODELS_LIB_SHA256,
                   "models_lib_comparison": {"status": "match"}}
        report = {
            "environment": {"backend": {"resolved": "batch"}, "remote": receipt,
                            "netlist_sha256": sha, "request_identity": run.request_identity(request)},
            "corners": [corner],
        }
        return request, report

    def test_receipted_deck_from_previous_design_cannot_be_recorded(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        repo, out = root / "repo", root / "run"
        script = repo / "sim/clock_skew/run.py"
        script.parent.mkdir(parents=True)
        # Stand in for xschem: emit a walk deck from the tracked driver source.
        script.write_text("from pathlib import Path\nimport sys\n"
                          "out = Path(sys.argv[2])\nout.mkdir()\n"
                          "(out / 'low_2.spice').write_bytes(Path('driver.sch').read_bytes())\n")
        driver = repo / "driver.sch"
        driver.write_bytes(b"w=15u m=1")

        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=test", "-c",
                                            "user.email=test@example.org", "-c",
                                            "commit.gpgsign=false", *args], cwd=repo, text=True).strip()

        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "original design")
        subprocess.run([sys.executable, "-E", "-m", "sim.clock_skew.run", "render", out],
                       cwd=repo, check=True)
        walks = {"low_2": [0, 1023, 0]}
        deck = (out / "low_2.spice").read_bytes()
        request, report = self.batch_evidence("low_2.spice", deck, walks["low_2"])
        request_path = out / "low_2__retry.request.json"
        request_path.write_text(json.dumps(request))
        report_path = out / "out/low_2__retry/report.json"
        report_path.parent.mkdir(parents=True)
        report_path.write_text(json.dumps(report))
        inputs = {"low_2.spice": deck, request_path.name: request_path.read_bytes()}
        _, corners, errors = run.load_reports(out, walks, inputs)
        self.assertFalse(errors)
        self.assertEqual(corners[self.point]["low_2"]["status"], "pass")

        pdk = SimpleNamespace(name="sg13g2", path=root)
        with (patch.object(bench, "ROOT", repo), patch.object(bench, "walks", return_value=walks),
              patch.object(run, "find_pdk", return_value=pdk), patch.object(run, "HERE", root)):
            self.assertEqual(run.verify_design_revision(inputs, walks, pdk), git("rev-parse", "HEAD"))
            driver.write_bytes(b"w=7.5u m=2")
            git("commit", "-qam", "split the PMOS")
            # Even a dirty checkout matching the old job must not stand in for HEAD.
            driver.write_bytes(deck)
            with self.assertRaisesRegex(ValueError, rf"low_2\.spice.*{git('rev-parse', 'HEAD')}"):
                run.record(out, "")
            self.assertFalse((root / "records").exists())

    def test_retry_requires_matching_deck_measurements_and_fleet_worker(self):
        point = self.point
        walk = [0, 1023, 0]
        name = "carries_1__retry"
        deck = b"Xdrv0 unary_0 ck gp0 gm0 vdd 0 switch_driver\n"
        request, report = self.batch_evidence("carries_1.spice", deck, walk)
        receipt = report["environment"]["remote"]
        pinned = run.MODEL_DEPENDENCY_SHA256
        analysis = request["analysis"]
        inputs = {"carries_1.spice": deck, f"{name}.request.json": json.dumps(request).encode()}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            path = out / "out" / name / "report.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(report))
            _, corners, errors = run.load_reports(out, {"carries_1": walk}, inputs)
            self.assertFalse(errors)
            self.assertIn("carries_1", corners[point])

            request["analysis"] = {"kind": "tran", "args": "10p 10n"}
            inputs[f"{name}.request.json"] = json.dumps(request).encode()
            _, corners, errors = run.load_reports(out, {"carries_1": walk}, inputs)
            self.assertNotIn("carries_1", corners.get(point, {}))
            self.assertIn("measurement request mismatch", errors[point][0])
            # A matching identity cannot excuse a shortened or late-starting run.
            stop = f"{bench.tstop(walk) * 1e9:.1f}n"
            for args in (f"10p {bench.tstop(walk) * 1e9 - 9:.1f}n 0 100p",
                         f"10p {stop} 5n 100p", f"10p {stop}"):
                with self.subTest(args=args):
                    request["analysis"] = {"kind": "tran", "args": args}
                    inputs[f"{name}.request.json"] = json.dumps(request).encode()
                    path.write_text(json.dumps(report | {"environment": report["environment"] | {
                        "request_identity": run.request_identity(request)}}))
                    _, corners, errors = run.load_reports(out, {"carries_1": walk}, inputs)
                    self.assertNotIn("carries_1", corners.get(point, {}))
                    self.assertIn("does not span", errors[point][0])
            path.write_text(json.dumps(report))
            request["analysis"] = analysis
            inputs[f"{name}.request.json"] = json.dumps(request).encode()

            for field, value in (("runner_models_lib_sha256", run.digest(b"other models")),
                                 ("runner_models_lib_sha256", None),
                                 ("models_lib_comparison", {"status": "mismatch"}),
                                 ("models_lib_comparison", None),
                                 ("runner_model_library_closure", self.model_closure(pinned | {
                                     "sg13g2_moslv_mod.lib": run.digest(b"other")})),
                                 ("runner_model_library_closure", self.model_closure(pinned, "mos_tt")),
                                 ("runner_model_library_closure", None),
                                 ("runner_model_library_closure_status", "unreported")):
                with self.subTest(field=field, value=value):
                    path.write_text(json.dumps(report | {"environment": report["environment"] | {
                        "remote": receipt | {field: value}}}))
                    _, corners, errors = run.load_reports(out, {"carries_1": walk}, inputs)
                    self.assertNotIn("carries_1", corners.get(point, {}))
                    self.assertIn("worker model library", errors[point][0])

            report["environment"]["backend"]["resolved"] = "local"
            path.write_text(json.dumps(report))
            _, corners, errors = run.load_reports(out, {"carries_1": walk}, inputs)
            self.assertNotIn("carries_1", corners.get(point, {}))
            self.assertIn("batch worker receipt", errors[point][0])

            report["environment"]["backend"]["resolved"] = "batch"
            path.write_text(json.dumps(report))
            inputs["carries_1.spice"] = deck.replace(b"gp0 gm0", b"gm0 gp0")
            _, corners, errors = run.load_reports(out, {"carries_1": walk}, inputs)
            self.assertNotIn(point, corners)
            self.assertIn("worker netlist SHA-256", errors[point][0])

    def test_aggregate_cannot_inherit_another_workers_hash(self):
        expected = run.digest(b"deck")
        first = {"job_id": "A", "netlist_closure_verified_by": "worker",
                 "runner_netlist_closure": [{"sha256": expected}]}
        second = {"job_id": "B", "netlist_closure_verified_by": "worker",
                  "runner_netlist_closure": [{"sha256": run.digest(b"edited")}]}
        report = {"environment": {
            "backend": {"resolved": "batch"}, "netlist_sha256": expected,
            "remote": {"fleet": [first, second]}}}
        self.assertTrue(run.verified_hash(report, {"job_id": "A"}, expected))
        self.assertFalse(run.verified_hash(report, {"job_id": "B"}, expected))
        self.assertFalse(run.verified_hash(report, {}, expected))


if __name__ == "__main__":
    unittest.main()
