"""Characterize the reference receiver and VBIAS/VCAS replica bias network.

    python3 sim/bias-network/run.py                      # batch fleet
    python3 sim/bias-network/run.py --backend local-parallel

Netlists design/bias_network.sch and design/lsb_cell.sch with ``klt netlist``,
runs one ``klt sim`` deck list, checks every measurement and writes a record.
"""
from __future__ import annotations

import argparse
import cmath
import csv
import gzip
import hashlib
import itertools
import json
import math
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from sim.harness import report, toolchain
from sim.harness.pdk import find_pdk

CORNERS = ("tt", "ss", "ff", "sf", "fs")
TEMPS = (-40, 27, 125)
RAILS = (1.08, 1.20, 1.32)
REFERENCES_UA = (30.65489, 31.28050, 31.90611)
CASE_FIELDS = ("corner", "temp_c", "rail_v", "iref_uA")
DROPS = tuple(i / 1000 for i in range(0, 151, 5))
# (selection, drop) in the order the mismatch deck applies them.
STATES = tuple(itertools.product(("P", "M"), (0, 0.150)))
DRAWS = 1000
SEED_BASE = 20261231
UNITS = 1023  # active array units whose gates load VBIAS and VCAS
CPINS_PF = (2, 20, 200, 1000)  # assumed capacitance on the IREF pin
OSDI = ("psp103.osdi", "psp103_nqs.osdi")
SIM_STREAMS = ("stdout.bin", "stderr.bin")
SIM_ERROR = re.compile(
    r"^(?:error\b|fatal\b|doanalyses:|simulation (?:aborted|interrupted)\b"
    r"|command .*\bignored\.|.*: no such command available)",
    re.IGNORECASE,
)
KINDS = {"dc": ("bias.dat", "dc_P.dat", "dc_M.dat"), "mismatch": ("draws.dat",),
         "stability": ("gates.dat", *(f"ac_{c}p.dat" for c in CPINS_PF))}
R_MIN_OHM = 100e6
ALLOCATION_PCT = 6.0
FIXED_RECORD = ROOT / "sim/unit-cell/corners/20261230-213129-ad6a2af"
SUPERSEDED_RECORD = "20261231-040434-cb73ce5"
BIAS_SUBCKT = ".subckt bias_network IREF VBIAS VDD VSS"
NETLISTS = ("lsb_cell.spice", "bias_network.spice", "bias_network_mismatch.spice")
MEAN_WRAPPER = "receiver_mean.spice"
# Footprint assumptions, µm and µm².
FOLLOWER_TAIL_UM2 = 33 * 12
ROUTING_FRACTION = 0.20
END_DUMMIES = 4


def cases():
    return list(itertools.product(CORNERS, TEMPS, RAILS, REFERENCES_UA))


def case_id(case):
    corner, temp, rail, ref = case
    return f"{corner}_{temp}c_{rail:.2f}v_{ref:.5f}ua"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def body(text):
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.startswith("*")]


def nominal_cell(text):
    """A copy of the exported cell with local variation disabled on every device."""
    lines = body(text)
    if lines[0] != ".subckt lsb_cell P M GP GM VBIAS VCAS VSS" or lines[-1] != ".ends":
        raise ValueError("unexpected cell export")
    devices = [line + " mm_ok=0" for line in lines[1:-1]]
    if len(devices) != 4 or not all(d.startswith("X") for d in devices):
        raise ValueError("expected four cell devices")
    return "\n".join([lines[0].replace("lsb_cell", "lsb_cell_nominal"), *devices, ".ends", ""])


def mismatch_network(text, receiver_model="physical"):
    """Use separate physical devices or the distribution of their group mean."""
    lines = body(text)
    if lines[0] != BIAS_SUBCKT or lines[-1] != ".ends":
        raise ValueError("unexpected bias network export")
    out = [BIAS_SUBCKT.replace("bias_network ", "bias_network_mismatch ", 1)]
    for line in lines[1:-1]:
        name, *device, multiplicity = line.split()
        if not name.startswith("X") or not multiplicity.startswith("m="):
            raise ValueError(f"expected a MOS wrapper with explicit multiplicity: {line}")
        count = int(multiplicity.removeprefix("m="))
        if count < 1:
            raise ValueError(f"invalid multiplicity: {line}")
        if count == 1:
            out.append(line)
        elif receiver_model == "mean":
            if device[4] != "sg13_lv_nmos":
                raise ValueError(f"expected an SG13G2 LV NMOS receiver: {line}")
            device[4] = "sg13_lv_nmos_mean"
            out.append(" ".join([name, *device, multiplicity]))
        else:
            pins_and_params = " ".join(device)
            out.extend(f"{name}_{i} {pins_and_params} m=1" for i in range(1, count + 1))
    return "\n".join([*out, ".ends", ""])


def receiver_mean_wrapper(model_text):
    """Use the distribution of the mean of independent W and L draws."""
    wrapper = re.search(r"(?ms)^\.subckt sg13_lv_nmos .*?^\.ends\b[^\n]*", model_text)
    if not wrapper:
        raise ValueError("SG13G2 mismatch NMOS wrapper is missing")
    text = wrapper[0].replace(".subckt sg13_lv_nmos ", ".subckt sg13_lv_nmos_mean ", 1)
    text = text.replace(".include sg13g2_moslv_parm.lib", ".include models/sg13g2_moslv_parm.lib")
    for axis in ("dw", "dl"):
        coefficient = f"sg13g2_lv_nmos_{axis}_mm"
        text, count = re.subn(rf"(agauss\(\w+, ){coefficient},",
                              rf"\g<1>{coefficient}/sqrt(m),", text)
        if not count:
            raise ValueError(f"SG13G2 mismatch coefficient {coefficient} is missing")
    return text + "\n"


def open_loop_network(text):
    """Separate the follower gate from IREF so the stability deck can break the loop."""
    lines = body(text)
    if lines[0] != BIAS_SUBCKT:
        raise ValueError("unexpected pin order in bias network export")
    out, changed = [lines[0].replace("bias_network IREF VBIAS", "bias_network_open IREF VBIAS FG")], 0
    for line in lines[1:]:
        words = line.split()
        if words[0] == "XMFOL":
            if words[2] != "IREF":
                raise ValueError("follower gate is not on IREF")
            words[2], changed = "FG", changed + 1
        out.append(" ".join(words))
    if changed != 1:
        raise ValueError("follower not found in bias network export")
    return "\n".join(out) + "\n"


def netlist(source, output, pdk):
    rc = pdk.path / "libs.tech/xschem/xschemrc"
    subprocess.run(["klt", "netlist", str(source), "--rcfile", str(rc), "--block",
                    "--no-provenance-header", "--relative-paths", "--pdk", pdk.variant,
                    "--pdk-root", str(pdk.path.parent), "-o", str(output)],
                   check=True, stdout=subprocess.DEVNULL)
    return output.read_text()


def fill(template, values):
    for key, value in values.items():
        template = template.replace(f"@{key}@", str(value))
    if "@" in template:
        raise ValueError("unfilled template token")
    return template


def render(work, pdk, receiver_model="physical"):
    ngspice = pdk.model_lib.parent.parent
    shutil.copytree(ngspice / "models", work / "models")
    (work / "osdi").mkdir()
    for name in OSDI:
        shutil.copy(ngspice / "osdi" / name, work / "osdi" / name)
    cell = netlist(ROOT / "design/lsb_cell.sch", work / "lsb_cell.spice", pdk)
    network = netlist(ROOT / "design/bias_network.sch", work / "bias_network.spice", pdk)
    if body(cell) != body((FIXED_RECORD / "lsb_cell.spice").read_text()):
        raise ValueError("cell netlist differs from the fixed-bias comparison record")
    (work / "lsb_cell_nominal.spice").write_text(nominal_cell(cell))
    (work / "bias_network_mismatch.spice").write_text(mismatch_network(network, receiver_model))
    if receiver_model == "mean":
        model = ngspice / "models/sg13g2_moslv_mod_mismatch.lib"
        (work / MEAN_WRAPPER).write_text(receiver_mean_wrapper(model.read_text()))
    (work / "bias_network_open.spice").write_text(open_loop_network(network))
    templates = {kind: (HERE / f"{kind}.spice.in").read_text() for kind in KINDS}
    decks = []
    for index, case in enumerate(cases()):
        corner, temp, rail, ref = case
        for kind, outputs in KINDS.items():
            name = f"{kind}-{case_id(case)}"
            values = dict(ID=name, CORNER=corner, TEMP=temp, RAIL=rail, IREF=ref,
                          POINTS=len(DROPS), STEP=DROPS[1], LOW=round(rail - DROPS[-1], 6),
                          SEED=SEED_BASE + index, DRAWS=DRAWS, UNITS=UNITS, SRC_M=9 * UNITS,
                          RECEIVER_MODEL=(f".include {MEAN_WRAPPER}" if receiver_model == "mean" else ""))
            (work / f"{name}.spice").write_text(fill(templates[kind], values))
            decks.append({"id": name, "deck": f"{name}.spice", "outputs": list(outputs),
                          "timeout_s": 900})
    request = {"models": {"pdk": pdk.variant}, "decks": decks,
               "options": {"max_workers": 8, "ngspice_init": ["set num_threads=1"]},
               "batch": {"job_timeout_s": 3600, "max_units_per_job": 81}}
    (work / "request.json").write_text(json.dumps(request, indent=1) + "\n")


def numeric_rows(path, columns):
    with Path(path).open() as stream:
        for number, line in enumerate(stream, 1):
            row = tuple(map(float, line.split()))
            if len(row) != columns or not all(map(math.isfinite, row)):
                raise ValueError(f"{path}:{number}: incomplete or nonfinite data")
            yield row


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def bias_point(directory, rail):
    (row,) = numeric_rows(directory / "bias.dat", 8)
    _, vbias, vcas, vrx, vsrc, ip, im, idd = row
    if not (0 < vbias < vcas < rail and 0 < vrx < vcas and 0 < vsrc < vcas
            and ip > 0 and im > 0 and idd > 0):
        raise ValueError(f"{directory}: invalid bias operating point {row}")
    return dict(vbias_v=vbias, vcas_v=vcas, receiver_vds_v=vrx, cell_vds_v=vsrc,
                p_a=ip, m_a=im, follower_supply_a=idd)


def dc_points(directory, rail, selection):
    path = Path(directory) / f"dc_{selection}.dat"
    grid = itertools.product(DROPS, DROPS)
    for (other_drop, drop), row in zip(grid, numeric_rows(path, 9), strict=True):
        _, vs, vo, current, leakage, drain, transfer, vbias, vcas = row
        if not (close(vs, rail - drop) and close(vo, rail - other_drop)):
            raise ValueError(f"{path}: wrong pin voltages for drops {drop}, {other_drop}")
        if current <= 0 or not 0 < drain < vs or not 0 < vbias < vcas < rail:
            raise ValueError(f"{path}: invalid operating point at {vs}, {vo}")
        # ngspice reports current INTO the voltage source, opposite to sink current.
        resistance = -1 / transfer if transfer else 0.0
        yield drop, other_drop, vs, vo, current, leakage, drain, vbias, vcas, resistance


def draw_points(directory, rail):
    path = Path(directory) / "draws.dat"
    expected = itertools.product(range(1, DRAWS + 1), enumerate(STATES))
    for (draw, (state, (selection, drop))), row in zip(expected, numeric_rows(path, 9), strict=True):
        _, number, index, p, m, vbias, vcas, ip, im = row
        pins = (rail - drop, rail) if selection == "P" else (rail, rail - drop)
        if number != draw or index != state or not (close(p, pins[0]) and close(m, pins[1])):
            raise ValueError(f"{path}: wrong draw or terminal voltages at draw {draw}, state {state}")
        selected = ip if selection == "P" else im
        if selected <= 0 or not 0 < vbias < vcas < rail:
            raise ValueError(f"{path}: invalid point at draw {draw}, state {state}")
        yield draw, selection, drop, vbias, vcas, selected


def loop_margin(path):
    """(DC loop gain, unity-gain Hz, phase margin) from v(iref) per unit drive of fg."""
    gains = [(f, -complex(re, im)) for f, re, im in numeric_rows(path, 3)]
    if len(gains) < 300:
        raise ValueError(f"{path}: truncated AC sweep")
    phase = [math.degrees(cmath.phase(gains[0][1]))]
    for _, gain in gains[1:]:
        value = math.degrees(cmath.phase(gain))
        phase.append(value - 360 * round((value - phase[-1]) / 360))
    for i in range(1, len(gains)):
        if abs(gains[i - 1][1]) >= 1 > abs(gains[i][1]):
            return abs(gains[0][1]), gains[i][0], 180 + phase[i]
    raise ValueError(f"{path}: loop gain never crosses unity")


def check_units(report_data, out, kinds=KINDS):
    """Every requested deck completed exactly once, with all of its outputs."""
    wanted = {f"{kind}-{case_id(case)}": kind for case in cases() for kind in kinds}
    units = report_data["units"]
    ids = [unit["id"] for unit in units]
    if sorted(ids) != sorted(wanted):
        raise ValueError(f"expected {len(wanted)} distinct units, got {len(ids)} "
                         f"({len(set(ids) & set(wanted))} requested)")
    for unit in units:
        directory = Path(out) / unit["id"]
        if unit["status"] != "pass" or unit.get("missing_outputs"):
            raise ValueError(f"{unit['id']}: status {unit['status']}")
        done = False
        for name in SIM_STREAMS:
            path = directory / name
            if not path.is_file():
                raise ValueError(f"{unit['id']}: missing {name}")
            with path.open(errors="replace") as stream:
                for line in stream:
                    line = line.strip()
                    if SIM_ERROR.match(line):
                        raise ValueError(f"{unit['id']} {name}: {line}")
                    if name == "stdout.bin" and line == "DONE":
                        done = True
        if not done:
            raise ValueError(f"{unit['id']}: deck did not finish")
        for name in kinds[wanted[unit["id"]]]:
            if not (directory / name).is_file():
                raise ValueError(f"{unit['id']}: missing {name}")
        major = toolchain.parse_ngspice_major(f"ngspice-{unit['engine_version']}")
        if major is None or major < toolchain.load_pins()["ngspice_min_major"]:
            raise ValueError(f"{unit['id']}: ngspice {unit['engine_version']}")


def fixed_bias_currents():
    """Rail/rail selected current of the fixed-bias record, per case and selection."""
    currents = {}
    with gzip.open(FIXED_RECORD / "dc.csv.gz", "rt") as stream:
        for row in csv.DictReader(stream):
            rail = float(row["rail_v"])
            if close(float(row["selected_v"]), rail) and close(float(row["other_v"]), rail):
                case = (row["corner"], int(row["temp_c"]), rail, round(float(row["iref_uA"]), 5))
                currents[case, row["selection"]] = float(row["selected_a"])
    missing = [(c, q) for c in cases() for q in "PM" if (c, q) not in currents]
    if missing:
        raise ValueError(f"fixed-bias record lacks {len(missing)} conditions")
    return currents


def footprint(network_text):
    plan = json.loads((ROOT / "layout/floorplan.json").read_text())
    width, height = plan["unit_pitch_um"]
    reserved = sum(b["width"] * b["height"] for b in plan["blocks_um"]
                   if b["name"].startswith("bias_reference"))
    multiplicity = {words[0]: int(words[-1].removeprefix("m="))
                    for words in (line.split() for line in body(network_text)[1:-1])}
    # One receiver unit is nine source devices plus one cascode, the cell footprint.
    if multiplicity["XMSRC"] % 9 or multiplicity["XMSRC"] // 9 != multiplicity["XMCAS"]:
        raise ValueError("receiver is not a whole number of cell units")
    units = multiplicity["XMCAS"]
    active = units * width * height + FOLLOWER_TAIL_UM2
    dummies = END_DUMMIES * width * height
    routing = ROUTING_FRACTION * active
    total = active + dummies + routing
    return dict(reserved_um2=reserved, unit_um2=width * height, units=units,
                receiver_um2=units * width * height, follower_tail_um2=FOLLOWER_TAIL_UM2,
                end_dummies_um2=dummies, routing_um2=routing, total_um2=total,
                margin_um2=reserved - total, margin_without_dummies_um2=reserved - active - routing)


def table(path, header, rows):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def mismatch_tables(out):
    draws, stats = [], []
    for index, case in enumerate(cases()):
        name = case_id(case)
        series = {state: [] for state in STATES}
        seed = SEED_BASE + index
        for draw, selection, drop, vbias, vcas, current in draw_points(out / f"mismatch-{name}", case[2]):
            draws.append((*case, seed, draw, selection, drop, vbias, vcas, current))
            series[selection, drop].append(current)
        for (selection, drop), values in series.items():
            avg, sd = mean(values), stdev(values)
            if sd <= 0:
                raise ValueError(f"mismatch-{name}: no variation in {selection}, {drop}")
            stats.append((*case, selection, drop, seed, len(values), avg, sd, 100 * sd / avg))
    return draws, stats


def analyse(out):
    """Parse every unit into the record's tables. Raises on any invalid measurement."""
    fixed = fixed_bias_currents()
    results, dc, loops = [], [], []
    for case in cases():
        rail, ref = case[2], case[3]
        name = case_id(case)
        directory = out / f"dc-{name}"
        point = bias_point(directory, rail)
        unit = ref * 1e-6 / 16
        row = dict(zip(CASE_FIELDS, case), **point)
        for q in "PM":
            worst = None
            for drop, other, vs, vo, cur, leak, drain, vb, vc, r in dc_points(directory, rail, q):
                if drop == 0 and other == 0 and not math.isclose(cur, point[f"{q.lower()}_a"], rel_tol=1e-6):
                    raise ValueError(f"{directory}: sweep and operating point disagree")
                dc.append((*case, q, vs, vo, cur, leak, drain, vb, vc, r))
                if worst is None or r < worst[0]:
                    worst = (r, vs, vo)
            current = point[f"{q.lower()}_a"]
            row.update({
                f"{q}_error_vs_iref16_pct": 100 * (current / unit - 1),
                f"{q}_fixed_bias_a": fixed[case, q],
                f"{q}_error_vs_fixed_pct": 100 * (current / fixed[case, q] - 1),
                f"{q}_allocation_miss": int(abs(current / unit - 1) > ALLOCATION_PCT / 100),
                f"{q}_min_r_ohm": worst[0], f"{q}_min_r_selected_v": worst[1],
                f"{q}_min_r_other_v": worst[2]})
        results.append(row)
        directory = out / f"stability-{name}"
        (gates,) = numeric_rows(directory / "gates.dat", 3)
        for cpin in CPINS_PF:
            gain, unity, margin = loop_margin(directory / f"ac_{cpin}p.dat")
            loops.append((*case, cpin, gain, unity, margin, gates[1], gates[2]))
    draws, stats = mismatch_tables(out)
    return results, dc, draws, stats, loops


def where(case):
    corner, temp, rail, ref = case
    return f"{corner}, {temp} °C, {rail:.2f} V, {ref:.5f} µA"


def record(work, git, provenance):
    out = work / "out"
    report_data = json.loads((work / "report.json").read_text())
    check_units(report_data, out)
    network = (work / "bias_network.spice").read_text()
    receiver_model = provenance["receiver_model"]
    if (work / "bias_network_mismatch.spice").read_text() != mismatch_network(network, receiver_model):
        raise ValueError("mismatch netlist differs from the rendered bias network")
    results, dc, draws, stats, loops = analyse(out)
    size = footprint(network)

    record_id, bundle = report.reserve_record_id(ROOT, HERE, git=git)
    remote = report_data["environment"].get("remote") or {}
    provenance = dict(provenance, engines=sorted({u["engine_version"] for u in report_data["units"]}),
                      klt=report_data["environment"].get("klt_version"),
                      job_ids=[s["job_id"] for s in remote.get("shards", [])])
    (bundle / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    for name in NETLISTS:
        shutil.copy(work / name, bundle / name)
    header = list(results[0])
    table(bundle / "results.csv", header, [[r[k] for k in header] for r in results])
    table(bundle / "dc.csv.gz", (*CASE_FIELDS, "selection", "selected_v", "other_v", "selected_a",
                                 "other_a", "source_drain_v", "vbias_v", "vcas_v", "r_out_ohm"), dc)
    table(bundle / "draws.csv.gz", (*CASE_FIELDS, "seed", "draw", "selection", "drop_v",
                                    "vbias_v", "vcas_v", "unit_a"), draws)
    table(bundle / "mismatch.csv", (*CASE_FIELDS, "selection", "drop_v", "seed", "n", "mean_a",
                                    "sample_sd_a", "sigma_over_mean_pct"), stats)
    table(bundle / "stability.csv", (*CASE_FIELDS, "cpin_pf", "dc_loop_gain", "unity_hz",
                                     "phase_margin_deg", "array_vbias_gate_a",
                                     "array_vcas_gate_a"), loops)
    with tarfile.open(bundle / "decks.tar.gz", "w:gz") as decks, \
            tarfile.open(bundle / "logs.tar.gz", "w:gz") as logs:
        for path in sorted(work.glob("*.spice")):
            if path.name != MEAN_WRAPPER:
                # The pinned PDK supplies the wrapper source. The bundle hashes its generated copy.
                decks.add(path, arcname=path.name)
        for unit in sorted(report_data["units"], key=lambda unit: unit["id"]):
            for name in SIM_STREAMS:
                logs.add(out / unit["id"] / name, arcname=f"{unit['id']}/{name}")

    selections = [(r, q) for r in results for q in "PM"]
    misses = sum(r[f"{q}_allocation_miss"] for r, q in selections)
    low_r, q_r = min(selections, key=lambda x: x[0][f"{x[1]}_min_r_ohm"])
    unresolved = sum(row[-1] <= 0 for row in dc)
    pm = min(loops, key=lambda x: x[7])
    passed = (not misses and not unresolved and low_r[f"{q_r}_min_r_ohm"] >= R_MIN_OHM
              and pm[7] > 0)
    case_of = lambda r: tuple(r[k] for k in CASE_FIELDS)

    def extremes(label, key, scale, unit_name, digits):
        pairs = [(r[key], case_of(r)) for r in results]
        (lo, lo_at), (hi, hi_at) = min(pairs), max(pairs)
        return (f"| {label} | {lo*scale:.{digits}f} {unit_name} ({where(lo_at)}) "
                f"| {hi*scale:.{digits}f} {unit_name} ({where(hi_at)}) |")

    spread = [s[-1] for s in stats]
    worst_spread = max(stats, key=lambda s: s[-1])
    vcas_gate_na = [x[9] * 1e9 for x in loops]
    link = f"../corners/{record_id}"
    lines = [
        f"# Reference receiver and bias network · {'PASS' if passed else 'FAIL'}", "",
        f"Fixture revision `{git['commit']}`" + (" (dirty)" if git["dirty"] else "") + ". "
        "Schematic level, no extracted parasitics. VBIAS and VCAS come from "
        "`bias_network` in every measurement.", "",
        f"Supersedes [{SUPERSEDED_RECORD}]({SUPERSEDED_RECORD}.md). The updated mismatch "
        "experiment accounts for independent receiver-device variation.", "",
        "## Coverage", "",
        "| Experiment | Requested | Completed |", "|---|---:|---:|",
        f"| Process/temperature/supply/reference cases | {len(cases())} | {len(results)} |",
        f"| Two-pin DC grid points | {len(cases())*2*len(DROPS)**2} | {len(dc)} |",
        f"| Mismatch conditions | {len(cases())*4} | {len(stats)} |",
        f"| Draws per condition | {DRAWS} | {min(s[-4] for s in stats)} |",
        f"| Loop-gain sweeps | {len(cases())*len(CPINS_PF)} | {len(loops)} |", "",
        "## Biases and systematic error", "",
        "| Quantity | Minimum | Maximum |", "|---|---|---|",
        extremes("VBIAS", "vbias_v", 1, "V", 4),
        extremes("VCAS (IREF pin)", "vcas_v", 1, "V", 4),
        extremes("Cell source VDS", "cell_vds_v", 1, "V", 4),
        extremes("P current", "p_a", 1e6, "µA", 5),
        extremes("P error vs Iref/16", "P_error_vs_iref16_pct", 1, "%", 4),
        extremes("M error vs Iref/16", "M_error_vs_iref16_pct", 1, "%", 4),
        extremes("P error vs fixed bias", "P_error_vs_fixed_pct", 1, "%", 4),
        extremes("M error vs fixed bias", "M_error_vs_fixed_pct", 1, "%", 4),
        extremes("Follower supply current", "follower_supply_a", 1e6, "µA", 3), "",
        f"**Allocation misses (±{ALLOCATION_PCT:g}% of Iref/16, §1): {misses} of "
        f"{len(selections)}.**", "",
        "## Compliance", "",
        f"Minimum incremental resistance **{low_r[f'{q_r}_min_r_ohm']/1e6:.4f} MΩ** at "
        f"{where(case_of(low_r))}, {q_r} selected at {low_r[f'{q_r}_min_r_selected_v']:.3f} V, "
        f"opposite pin at {low_r[f'{q_r}_min_r_other_v']:.3f} V. Nonpositive or unresolved "
        f"slopes: {unresolved}. Per-case minima and limiting pins are in `results.csv`.", "",
        "## Shared mismatch", "",
        ("The observed cell is nominal. The bias network samples 144 sources and 16 "
         "cascodes individually alongside the follower and tail. " if receiver_model == "physical" else
         "The observed cell is nominal. The receiver uses the distribution of the group mean "
         "for independent source and cascode variations. See the [fixture](../README.md) "
         "for the model and validation. ") + "σ/mean of the "
        f"induced unit current ranges from **{min(spread):.5f}%** to **{max(spread):.5f}%** "
        f"(worst at {where(worst_spread[:4])}, {worst_spread[4]} selected, "
        f"{worst_spread[5]*1000:g} mV drop, seed {worst_spread[6]}). This term is common to "
        "every unit on a die, so it does not average over the array.", "",
        "## Loop and array loading", "",
        f"The fixture loads VBIAS and VCAS with the gates of {UNITS} units and holds the array "
        f"source and cascode drain voltages fixed during AC. The minimum clamped-terminal "
        f"phase-margin estimate is **{pm[7]:.1f}°** ({where(pm[:4])}, {pm[4]} pF on IREF). "
        "The capacitance on the IREF pin is set by the integrating system:", "",
        "| Capacitance on IREF | Minimum phase margin (clamped terminals) |", "|---:|---:|",
        *[f"| {c} pF | {min(x[7] for x in loops if x[4] == c):.1f}° |" for c in CPINS_PF], "",
        "The runner uses a positive margin as its small-signal check. "
        f"DC loop gain spans {min(x[5] for x in loops):.2f} to {max(x[5] for x in loops):.1f} "
        f"and the unity-gain frequency {min(x[6] for x in loops)/1e3:.1f} to "
        f"{max(x[6] for x in loops)/1e3:.1f} kHz. The array draws up to "
        f"{max(abs(x[8]) for x in loops)*1e9:.2f} nA of gate current from VBIAS (supplied "
        f"by the follower). VCAS gate current ranges from {min(vcas_gate_na):+.3f} to "
        f"{max(vcas_gate_na):+.3f} nA with positive current flowing from IREF into the load "
        "and negative current flowing back into IREF. The fixture covers small-signal response.", "",
        "## Footprint estimate", "",
        "| Part | µm² |", "|---|---:|",
        f"| Receiver: {size['units']} cell-unit footprints of {size['unit_um2']:.0f} | {size['receiver_um2']:.0f} |",
        f"| Follower and tail allowance | {size['follower_tail_um2']:.0f} |",
        f"| {END_DUMMIES} end dummies (both ends of two rows) | {size['end_dummies_um2']:.0f} |",
        f"| Routing, {ROUTING_FRACTION:.0%} of receiver and follower/tail | {size['routing_um2']:.0f} |",
        f"| **Total** | **{size['total_um2']:.0f}** |",
        f"| Two 330 × 36 µm reservations | {size['reserved_um2']:.0f} |",
        f"| **Margin (negative is a shortfall)** | **{size['margin_um2']:.0f}** |",
        f"| Margin without the end dummies | {size['margin_without_dummies_um2']:.0f} |", "",
        "Assumes each receiver unit reuses the cell footprint (nine source devices and the "
        "cascode in the row the cell uses for cascode and switches), split 8 + 8 about the "
        "array centre. The dummy, follower and routing figures are allowances, not layout. "
        "No full dummy ring or decoupling is included. This does not ratify the macro area.", "",
        "## Files", "",
        f"[Per-case results]({link}/results.csv) · [DC grid]({link}/dc.csv.gz) · "
        f"[Draws]({link}/draws.csv.gz) · [Condition statistics]({link}/mismatch.csv) · "
        f"[Loop gain]({link}/stability.csv)", "",
        f"[Environment and hashes]({link}/provenance.json) · [bias netlist]({link}/bias_network.spice) · "
        f"[mismatch netlist]({link}/bias_network_mismatch.spice) · "
        f"[cell netlist]({link}/lsb_cell.spice) · [Decks]({link}/decks.tar.gz) · "
        f"[ngspice logs]({link}/logs.tar.gz)", "",
        "Fixed-bias comparison: [unit-cell record](../../unit-cell/records/20261230-213129-ad6a2af.md).", "",
    ]
    (HERE / "records").mkdir(exist_ok=True)
    path = HERE / "records" / f"{record_id}.md"
    with path.open("x") as stream:
        stream.write("\n".join(lines))
    report.finalize_bundle(bundle)
    print(path, flush=True)
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--backend", default="batch", choices=("batch", "local-parallel"))
    parser.add_argument("--receiver-model", default="physical", choices=("physical", "mean"),
                        help="receiver mismatch model (default: individual physical devices)")
    parser.add_argument("--record-only", type=Path, metavar="WORKDIR",
                        help="record a finished run without simulating again")
    args = parser.parse_args()
    if args.record_only:
        work = args.record_only.resolve()
        provenance = json.loads((work / "provenance.json").read_text())
        return 0 if record(work, provenance["fixture"], provenance) else 1
    pdk = find_pdk()
    drifts = toolchain.check_pdk(pdk.version, toolchain.load_pins().get("pdk_version"))
    if drifts:
        sys.exit(toolchain.format_drifts(drifts))
    build = HERE / "_build"
    build.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="run-", dir=build))
    print(f"Simulation workspace {work}", flush=True)
    git = report.git_provenance(ROOT)
    render(work, pdk, args.receiver_model)
    inputs = [*sorted((ROOT / "design").glob("*.s[cy][hm]")), Path(__file__).resolve(),
              *sorted(HERE.glob("*.spice.in"))]
    provenance = dict(
        fixture=git,
        receiver_model=args.receiver_model,
        input_sha256={str(p.relative_to(ROOT)): sha256(p) for p in inputs},
        netlist_sha256={name: sha256(work / name) for name in
                        (*NETLISTS, MEAN_WRAPPER) if (work / name).is_file()},
        pdk_version=pdk.version,
        pdk_commit=subprocess.check_output(["git", "-C", str(pdk.path), "rev-parse", "HEAD"],
                                           text=True).strip(),
        osdi_sha256={n: sha256(work / "osdi" / n) for n in OSDI},
        toolchain_pins=toolchain.load_pins(), python=platform.python_version())
    (work / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    command = ["klt", "sim", str(work / "request.json"), "--backend", args.backend,
               "-o", str(work / "out"), "--report-out", str(work / "report.json"),
               "--format", "json"]
    if args.backend == "batch":
        command += ["--wait-for-capacity", "600"]
    with (work / "klt-stdout.json").open("w") as stream:
        code = subprocess.run(command, stdout=stream).returncode
    if code:
        sys.exit(f"klt sim exited {code}; see {work}")
    return 0 if record(work, git, provenance) else 1


if __name__ == "__main__":
    sys.exit(main())
