"""Run and record the SG13G2 LSB cell qualification from its xschem schematic."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
import os
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from sim.harness import report, toolchain
from sim.harness.pdk import find_pdk
from sim.harness.runner import ngspice_version

CORNERS = ("tt", "ss", "ff", "sf", "fs")
TEMPS = (-40, 27, 125)
RAILS = (1.08, 1.20, 1.32)
REFERENCES_UA = tuple(round(31.2805 * scale, 8) for scale in (0.98, 1, 1.02))
DROPS = tuple(i / 1000 for i in range(0, 151, 5))
STATES = tuple(itertools.product(("P", "M"), (0, 0.150)))
DRAWS = 1000
CASE_FIELDS = ("corner", "temp_c", "rail_v", "iref_uA")
OSDI = ("psp103.osdi", "psp103_nqs.osdi")


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def netlist(work, pdk):
    """Use the same netlist for simulation, geometry accounting and archival."""
    rc = pdk.path / "libs.tech/xschem/xschemrc"
    profile = work / "xschem-profile"
    profile.mkdir()
    env = dict(os.environ, HOME=str(profile), PDK_ROOT=str(pdk.path.parent), PDK=pdk.variant)
    subprocess.run(["xschem", "-n", "-s", "-x", "-q", "--rcfile", str(rc),
                    "--tcl", "set top_is_subckt 1", "-o", str(work),
                    str(ROOT / "design/lsb_cell.sch")], check=True, env=env)
    path = work / "lsb_cell.spice"
    # Drop xschem's absolute checkout path from the comment above the subcircuit.
    lines = [line for line in path.read_text().splitlines() if not line.startswith("** sch_path:")]
    path.write_text("\n".join(lines) + "\n")
    if ".subckt lsb_cell P M GP GM VBIAS VCAS VSS" not in lines:
        raise ValueError("unexpected cell pin order in xschem export")
    devices = {line.split()[0]: line.split()[5:] for line in lines if line.startswith("X")}
    src = devices["XMSRC"]
    geom = dict(item.split("=") for item in src[1:])
    # The SG13 wrapper takes total width, with m parallel devices and ng fingers.
    if not all(geom[key].endswith("u") for key in ("w", "l")):
        raise ValueError("source W and L must be expressed in micrometres")
    area = float(geom["w"][:-1]) * float(geom["l"][:-1]) * int(geom["m"])
    version = subprocess.check_output(["xschem", "--version", "-x", "-q"], env=env, text=True)
    return " ".join(src), " ".join(devices["XMCAS"]), area, version.splitlines()[0]


def simulate(directory, name, section, temp, circuit):
    header = f"""LSB cell {name}, {section}, {temp} C
.control
set num_threads=1
pre_osdi ../osdi/psp103.osdi
pre_osdi ../osdi/psp103_nqs.osdi
.endc
.lib ../models/cornerMOSlv.lib mos_{section}
.temp {temp}
.options reltol=1e-6 abstol=1e-14 vntol=1e-8 itl1=500 itl2=250
"""
    deck = directory / f"{name}.spice"
    deck.write_text(header + circuit)
    log = deck.with_suffix(".log")
    with log.open("w") as stream:
        result = subprocess.run(["ngspice", "-n", "-b", deck.name], cwd=directory,
                                stdout=stream, stderr=subprocess.STDOUT,
                                env=dict(os.environ, OMP_NUM_THREADS="1"))
    if result.returncode or re.search(r"(?im)^\s*(error|fatal)\b|simulation\(s\) aborted",
                                      log.read_text()):
        raise RuntimeError(f"ngspice failed, see {log}")


def numeric_rows(path, columns):
    with path.open() as stream:
        for index, line in enumerate(stream, 1):
            row = tuple(map(float, line.split()))
            if len(row) != columns or not all(map(math.isfinite, row)):
                raise ValueError(f"{path}:{index}: incomplete or nonfinite data")
            yield row


def dc_points(directory, rail, selection):
    path = directory / f"dc_{selection}.dat"
    grid = itertools.product(DROPS, DROPS)
    for (other_drop, drop), row in zip(grid, numeric_rows(path, 7), strict=True):
        _, vs, vo, current, leakage, drain, transfer = row
        if abs(vs - (rail - drop)) > 1e-9 or abs(vo - (rail - other_drop)) > 1e-9:
            raise ValueError(f"{path}: wrong pin voltages for drops {drop}, {other_drop}")
        if current <= 0 or not 0 < drain < vs:
            raise ValueError(f"{path}: invalid selected operating point at {vs}, {vo}")
        # ngspice reports current INTO the voltage source, opposite to sink current.
        resistance = -1 / transfer if transfer else 0.0
        yield drop, other_drop, vs, vo, current, leakage, drain, resistance


def run_case(work, case, seed, templates, source, cascode):
    corner, temp, rail, ref = case
    directory = work / f"{corner}_{temp}c_{rail:.2f}v_{ref:.5f}ua"
    directory.mkdir()
    simulate(directory, "bias", corner, temp, templates["bias"].format(
        iref_uA=ref, source_model=source, cascode_model=cascode))
    (bias,) = numeric_rows(directory / "bias.dat", 5)
    _, vbias, vcas, isrc, icas = bias
    unit = ref * 1e-6 / 16
    if not (0 < vbias < vcas < rail and
            all(math.isclose(i, unit, rel_tol=1e-4) for i in (isrc, icas))):
        raise ValueError(f"{directory}: invalid replica biases or replica current {bias}")
    fixed = dict(rail=rail, vbias=vbias, vcas=vcas)
    drains = []
    for selection, steering in (("P", "sel other on 0"), ("M", "other sel 0 on")):
        simulate(directory, f"dc_{selection}", corner, temp, templates["dc"].format(
            **fixed, selection=selection, steering=steering, points=len(DROPS), step=DROPS[1]))
        for drop, other, _, _, _, _, drain, _ in dc_points(directory, rail, selection):
            if other == 0 and drop in (0, DROPS[-1]):
                drains.append(drain)
    simulate(directory, "mismatch", corner + "_mismatch", temp,
             templates["mismatch"].format(**fixed, low=round(rail - DROPS[-1], 6), source_model=source, seed=seed,
                 samples=DRAWS, **{f"d{i}": d for i, d in enumerate(drains)}))
    return directory, seed, drains


def mismatch_points(directory, rail, drains):
    path = directory / "draws.dat"
    expected = itertools.product(range(1, DRAWS + 1), enumerate(STATES))
    for (draw, (state, (selection, drop))), row in zip(expected, numeric_rows(path, 9), strict=True):
        index, p, m, gp, gm, drain, source, ip, im = row
        pins = (rail - drop, rail, rail, 0) if selection == "P" else (rail, rail - drop, 0, rail)
        if index != state or any(abs(a - b) > 1e-9 for a, b in zip(
                (p, m, gp, gm, drain), (*pins, drains[state]))):
            raise ValueError(f"{path}: wrong terminal voltages at draw {draw}, state {state}")
        selected = ip if selection == "P" else im
        if min(source, selected) <= 0:
            raise ValueError(f"{path}: nonpositive current at draw {draw}, state {state}")
        yield draw, selection, drop, source, ip, im


def record(work, git, provenance, area, cases, results):
    record_id, bundle = report.reserve_record_id(ROOT, HERE, git=git)
    (bundle / "lsb_cell.spice").write_bytes((work / "lsb_cell.spice").read_bytes())
    (bundle / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    worst_r = None
    worst_spread = {}
    dc_count = bad_r = mc_count = 0
    with (gzip.open(bundle / "dc.csv.gz", "wt") as dc_file,
          gzip.open(bundle / "draws.csv.gz", "wt") as draws_file,
          (bundle / "mismatch.csv").open("w") as stats_file,
          tarfile.open(bundle / "decks.tar.gz", "w:gz") as decks,
          tarfile.open(bundle / "logs.tar.gz", "w:gz") as logs):
        dc, draws, stats = (csv.writer(f) for f in (dc_file, draws_file, stats_file))
        dc.writerow((*CASE_FIELDS, "selection", "selected_v", "other_v", "selected_a", "other_a",
                     "source_drain_v", "r_out_ohm"))
        draws.writerow((*CASE_FIELDS, "seed", "draw", "selection", "drop_v", "source_a", "p_a", "m_a"))
        stats.writerow((*CASE_FIELDS, "selection", "drop_v", "experiment", "seed", "n",
                        "mean_a", "sample_sd_a", "sigma_over_mean_pct"))
        for case, (directory, seed, drains) in zip(cases, results, strict=True):
            rail = case[2]
            for path in sorted(directory.glob("*.spice")):
                decks.add(path, arcname=path.relative_to(work))
                logs.add(path.with_suffix(".log"), arcname=path.with_suffix(".log").relative_to(work))
            for selection in ("P", "M"):
                for _, _, vs, vo, cur, leak, drain, r in dc_points(directory, rail, selection):
                    dc.writerow((*case, selection, vs, vo, cur, leak, drain, r))
                    if worst_r is None or r < worst_r[0]:
                        worst_r = (r, *case, selection, vs, vo)
                    bad_r += r <= 0
                    dc_count += 1
            series = {(q, d, exp): [] for q, d in STATES for exp in ("source", "cell")}
            for draw, q, drop, src, ip, im in mismatch_points(directory, rail, drains):
                draws.writerow((*case, seed, draw, q, drop, src, ip, im))
                series[q, drop, "source"].append(src)
                series[q, drop, "cell"].append(ip if q == "P" else im)
            for (q, drop, exp), currents in series.items():
                avg, sd = mean(currents), stdev(currents)
                pct = 100 * sd / avg
                if sd <= 0:
                    raise ValueError(f"{directory}: zero mismatch in {q}, {drop}, {exp}")
                stats.writerow((*case, q, drop, exp, seed, len(currents), avg, sd, pct))
                if exp not in worst_spread or pct > worst_spread[exp][0]:
                    worst_spread[exp] = (pct, *case, q, drop, seed)
                mc_count += 1
    passed = area >= 800 and worst_r[0] >= 100e6 and not bad_r and worst_spread["source"][0] <= 0.5
    lines = [
        f"# LSB cell characterization · {'PASS' if passed else 'FAIL'}", "",
        f"Fixture revision `{git['commit']}`. Source gate area **{area:g} µm²**.", "",
        "| Experiment | Requested | Completed |",
        "|---|---:|---:|",
        f"| Deterministic PVT/reference/selection sweeps | {len(cases)*2} | {dc_count//len(DROPS)**2} |",
        f"| Two-pin DC grid points | {len(cases)*2*len(DROPS)**2} | {dc_count} |",
        f"| Mismatch conditions, source / complete | {len(cases)*4} each | {mc_count//2} each |",
        f"| Independent local draws per condition | {DRAWS} | {DRAWS} |", "",
    ]
    r, c, t, v, ref, q, vs, vo = worst_r
    lines += [f"Minimum incremental resistance **{r/1e6:.4f} MΩ** at {c}, {t} °C, "
              f"{v:.2f} V, {ref:.5f} µA reference, {q} selected at {vs:.3f} V, "
              f"opposite pin at {vo:.3f} V. Nonpositive or unresolved slopes: {bad_r}.", ""]
    for exp, (pct, c, t, v, ref, q, drop, seed) in worst_spread.items():
        lines += [f"Worst {exp} σ/mean **{pct:.5f}%** at {c}, {t} °C, {v:.2f} V, "
                  f"{ref:.5f} µA reference, {q} selected, {drop*1000:g} mV drop, seed {seed}.", ""]
    link = f"../corners/{record_id}"
    lines += [f"[Environment and hashes]({link}/provenance.json) · [xschem netlist]({link}/lsb_cell.spice) · "
              f"[Executed decks]({link}/decks.tar.gz) · [ngspice logs]({link}/logs.tar.gz)", "",
              f"[DC I–V and incremental resistance]({link}/dc.csv.gz) · "
              f"[Condition statistics]({link}/mismatch.csv) · [Raw local draws]({link}/draws.csv.gz)", ""]
    (HERE / "records").mkdir(exist_ok=True)
    path = HERE / "records" / f"{record_id}.md"
    with path.open("x") as stream:
        stream.write("\n".join(lines))
    report.finalize_bundle(bundle)
    print(path, flush=True)
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4, help="concurrent PVT/reference cases")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    pdk = find_pdk()
    spice = ngspice_version()
    drifts = toolchain.check(pdk.version, spice, platform.python_version())
    if drifts:
        sys.exit(toolchain.format_drifts(drifts))
    build = HERE / "_build"
    build.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="run-", dir=build))
    print(f"Simulation workspace {work}", flush=True)
    (work / "models").symlink_to(pdk.model_lib.parent)
    (work / "osdi").symlink_to(pdk.model_lib.parent.parent / "osdi")
    git = report.git_provenance(ROOT)
    source, cascode, area, xschem = netlist(work, pdk)
    templates = {key: (HERE / f"{key}.spice.in").read_text() for key in ("dc", "bias", "mismatch")}
    inputs = [ROOT / "design/lsb_cell.sch", ROOT / "design/lsb_cell.sym",
              Path(__file__).resolve(), *sorted(HERE.glob("*.spice.in"))]
    provenance = dict(fixture=git,
        input_sha256={str(p.relative_to(ROOT)): checksum(p) for p in inputs},
        netlist_sha256=checksum(work / "lsb_cell.spice"),
        pdk_version=pdk.version, pdk_commit=subprocess.check_output(
            ["git", "-C", pdk.path, "rev-parse", "HEAD"], text=True).strip(),
        osdi_sha256={n: checksum(work / "osdi" / n) for n in OSDI},
        toolchain_pins=toolchain.load_pins(), ngspice=spice, python=platform.python_version(),
        xschem=xschem)
    cases = list(itertools.product(CORNERS, TEMPS, RAILS, REFERENCES_UA))

    def run(index_case):
        index, case = index_case
        return run_case(work, case, 20261230 + index, templates, source, cascode)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = []
        for result in pool.map(run, enumerate(cases)):
            results.append(result)
            if len(results) % 15 == 0:
                print(f"Simulated {len(results)} of {len(cases)} PVT/reference cases", flush=True)
    return 0 if record(work, git, provenance, area, cases, results) else 1


if __name__ == "__main__":
    sys.exit(main())
