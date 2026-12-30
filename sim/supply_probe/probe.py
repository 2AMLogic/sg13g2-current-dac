"""DR-0001 LV/HV supply probes: render decks, then record the klt sim results.

    python3 -m sim.supply_probe.probe render <dir>
    klt sim <dir>/request.json -o <dir>/out --report-out <dir>/report.json \\
        --wait-for-capacity 600 --format json
    python3 -m sim.supply_probe.probe record <dir>

The decks are pre-composed (a klt sim ``decks`` request) because one deck holds
a gate-bias search followed by a biased output sweep. The pinned model cards
and the locally compiled OSDI objects ship with the job.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from sim.harness import report, toolchain
from sim.harness.pdk import find_pdk

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
COMPILER = "OpenVAF-Reloaded v24.0.3mob"
# The release binary does not report its version, so identify it by content:
# openvaf-r from the archive whose SHA-256 sim/README.md checks (4567e391...).
COMPILER_SHA256 = "360a7662833ba171966e84e936d4f0254815b5f9caf4ab3fde94789a0bf01a01"
OSDI = ("psp103.osdi", "psp103_nqs.osdi")
PAIRS = ("gs", "gd", "gb", "ds", "db", "sb")


def load_grid() -> dict:
    return json.loads((FIXTURES / "grid.json").read_text())


def dc_cases(grid: dict) -> list[dict]:
    return [
        {"id": f"dc_{fam}_{c}_{t}c_{v:.3f}v_{fs * 1e3:.1f}ma", "kind": "dc",
         "family": fam, "corner": c, "temp_c": t, "rail_v": v, "full_scale_a": fs}
        for fam, f in grid["families"].items()
        for c in grid["corners"]
        for t in grid["temperatures_c"]
        for v in f["array_rails_v"]
        for fs in grid["dc"]["full_scale_a"]
    ]


def tran_cases(grid: dict) -> list[dict]:
    return [
        {"id": f"tran_{fam}_{c}_{t}c_{v:.3f}v_load{n}", "kind": "tran",
         "family": fam, "corner": c, "temp_c": t, "rail_v": v, "load": n}
        for fam in grid["families"]
        for c in grid["corners"]
        for t in grid["temperatures_c"]
        for v in grid["tran"]["decoder_rails_v"]
        for n in range(len(grid["tran"]["loads_gp_gn_f"]))
    ]


def dc_devices() -> dict:
    """Instance -> (drain, gate, source, bulk) node names in the DC fixture."""
    return {
        "xrep": ("bias", "bias", "rep", "0"),
        "x1": ("mid", "gate", "0", "0"),
        "x2": ("tail", "bias", "mid", "0"),
        "x3": ("out", "on", "tail", "0"),
        "x4": ("other", "0", "tail", "0"),
    }


def tran_devices(first_stage: str) -> dict:
    inv = lambda q, d: {"xn": (q, d, "0", "0"), "xp": (q, d, "hi", "hi")}
    stages = {"xgp": inv("gp", "a"), "xgn": inv("gn", "b")}
    if first_stage == "inverter":
        stages.update(xa=inv("a", "r"), xb=inv("b", "s"))
        out = {}
    else:
        out = {"xan": ("a", "r", "0", "0"), "xbn": ("b", "s", "0", "0"),
               "xap": ("a", "b", "hi", "hi"), "xbp": ("b", "a", "hi", "hi")}
    for name, devs in stages.items():
        for k, nodes in devs.items():
            out[f"{name}.{k}"] = nodes
    return out


def pair_nodes(nodes: tuple, pair: str) -> tuple:
    index = {"d": 0, "g": 1, "s": 2, "b": 3}
    return nodes[index[pair[0]]], nodes[index[pair[1]]]


def fill(template: str, values: dict) -> str:
    for key, value in values.items():
        template = template.replace(f"@{key}@", str(value))
    # ngspice device vectors begin with '@'; only upper-case tokens are ours.
    left = re.findall(r"@[A-Z_]+@", template)
    if left:
        raise ValueError(f"unfilled tokens: {left}")
    return template


def compose(case: dict, grid: dict) -> str:
    fam = grid["families"][case["family"]]
    common = {
        "ID": case["id"], "LIB": fam["model_lib"], "CORNER": "mos_" + case["corner"],
        "TEMP": case["temp_c"], "NMOS": fam["nmos"],
    }
    v = case["rail_v"]
    if case["kind"] == "dc":
        d = grid["dc"]
        start, stop, step = d["gate_search_v"]
        return fill((FIXTURES / "dc_unit.spice.in").read_text(), {
            **common,
            "GATE_START": start, "GATE_STOP": stop, "GATE_STEP": step,
            "IU": f"{case['full_scale_a'] / d['units']:.12e}",
            "VB": fam["replica_vb_v"], "M": fam["source_multiplier"],
            "LSW": fam["switch_l_um"],
            "DRIVE": fam["on_gate_drive_v"] or v, "VDD": v,
            "OUT_SETUP": round(v - d["bias_setup_below_rail_v"], 6),
            "OUT_LO": round(v - d["compliance_window_v"], 6),
            "OUT_STEP": d["output_step_v"], "NPTS": d["output_points"],
        })
    cp, cn = grid["tran"]["loads_gp_gn_f"][case["load"]]
    hi = fam["driver_rail_v"] or v
    if fam["first_stage"] == "inverter":
        first = "Xa a r hi inv\nXb b s hi inv"
    else:
        n, p, length = fam["nmos"], fam["pmos"], f"{fam['driver_l_um']}u"
        first = "\n".join([
            f"Xan a r 0 0 {n} w=6u l={length}", f"Xbn b s 0 0 {n} w=6u l={length}",
            f"Xap a b hi hi {p} w=1u l={length}", f"Xbp b a hi hi {p} w=1u l={length}",
        ])
    stress = []
    for i, (dev, nodes) in enumerate(tran_devices(fam["first_stage"]).items()):
        for pair in PAIRS:
            a, b = pair_nodes(nodes, pair)
            if a == b:
                continue
            expr = f"v({a})-v({b})" if b != "0" else f"v({a})"
            if a == "0":
                expr = f"v({b})"
            name = f"s{i}_{pair}"
            stress += [f"let {name} = vecmax(abs({expr}))",
                       f"echo STRESS {dev} {pair}", f"print {name}"]
    return fill((FIXTURES / "tran_driver.spice.in").read_text(), {
        **common, "PMOS": fam["pmos"], "HI": hi, "DEC": v,
        "L": fam["driver_l_um"], "FIRST_STAGE": first, "CP": cp, "CN": cn,
        "HALF": round(hi / 2, 6), "STRESS": "\n".join(stress),
    })


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_revision(repo: Path) -> dict:
    paths = [HERE / "probe.py", *sorted(FIXTURES.iterdir())]
    rel = [str(p.relative_to(repo)) for p in paths]
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True,
                                    capture_output=True, text=True).stdout.strip()
    return {
        "commit": git("log", "-1", "--format=%H", "--", *rel),
        "dirty": bool(git("status", "--porcelain", "--", *rel)),
        "sha256": {r: sha256(p) for r, p in zip(rel, paths)},
    }


def render(out: Path) -> None:
    grid = load_grid()
    pdk = find_pdk()
    pins = toolchain.load_pins()
    drifts = toolchain.check_pdk(pdk.version, pins.get("pdk_version"))
    if drifts:
        sys.exit(toolchain.format_drifts(drifts))
    binary = shutil.which("openvaf-r")
    if not binary or sha256(Path(binary)) != COMPILER_SHA256:
        sys.exit(f"openvaf-r on PATH is not the {COMPILER} binary sim/README.md installs")
    compiler = f"{COMPILER} (binary sha256 {COMPILER_SHA256[:12]})"
    out.mkdir(parents=True, exist_ok=False)
    ngspice = pdk.model_lib.parent.parent
    shutil.copytree(ngspice / "models", out / "models")
    (out / "osdi").mkdir()
    for name in OSDI:
        shutil.copy(ngspice / "osdi" / name, out / "osdi" / name)
    cases = dc_cases(grid) + tran_cases(grid)
    for case in cases:
        (out / f"{case['id']}.spice").write_text(compose(case, grid))
    request = {
        "backend": "batch",
        "models": {"pdk": "ihp-sg13g2"},
        "decks": [{"id": c["id"], "deck": f"{c['id']}.spice", "timeout_s": 120}
                  for c in cases],
        "options": {"max_workers": 8, "ngspice_init": ["set num_threads=1"]},
        "batch": {"job_timeout_s": 3000},
    }
    (out / "request.json").write_text(json.dumps(request, indent=1) + "\n")
    commit = subprocess.run(["git", "-C", str(pdk.path), "rev-parse", "HEAD"],
                            check=True, capture_output=True, text=True).stdout.strip()
    provenance = {
        "pdk": {"version": pdk.version, "variant": pdk.variant},
        "pdk_commit": commit, "compiler": compiler,
        "osdi_sha256": {n: sha256(out / "osdi" / n) for n in OSDI},
        "model_sha256": {p.name: sha256(p) for p in sorted((out / "models").glob("*.lib"))
                         if "mos" in p.name.lower() or "svaricap" in p.name},
        "fixture": fixture_revision(HERE.parent.parent),
    }
    (out / "provenance.json").write_text(json.dumps(provenance, indent=1) + "\n")
    print(f"{len(cases)} decks in {out}")


# --- parsing ---------------------------------------------------------------

ASSIGN = re.compile(r"^(\S+) = (\S+)\s*$")


def blocks(text: str, markers: tuple) -> list[tuple[str, dict]]:
    """Split stdout at echo markers; collect the 'name = value' prints."""
    found: list[tuple[str, dict]] = []
    for line in text.splitlines():
        line = line.strip()
        if line.split(" ")[0] in markers:
            found.append((line, {}))
        elif found and (m := ASSIGN.match(line)):
            try:
                found[-1][1][m.group(1)] = float(m.group(2))
            except ValueError:
                pass
    return found


def parse_dc(text: str, case: dict, grid: dict) -> list[dict]:
    nmos = grid["families"][case["family"]]["nmos"]
    d = grid["dc"]
    parts = blocks(text, ("BIAS", "POINT", "DONE"))
    names = [p[0] for p in parts]
    expect = ["BIAS", *[f"POINT {k}" for k in range(d["output_points"])], "DONE"]
    if names != expect:
        raise ValueError(f"expected BIAS, {d['output_points']} points, DONE; got {len(names)} markers")
    gate = parts[0][1]["vgs_found"]
    rows = []
    for k, (_, q) in enumerate(parts[1:-1]):
        node = {n: q[f"v({n})"] for n in
                ("out", "gate", "bias", "rep", "mid", "tail", "on", "other")}
        node["0"] = 0.0
        want = case["rail_v"] - d["compliance_window_v"] + k * d["output_step_v"]
        if abs(node["out"] - want) > 1e-6 or abs(node["gate"] - gate) > 1e-6:
            raise ValueError(f"point {k}: applied voltages differ from the grid")
        dev = lambda x, p: q[f"@n.{x}.n{nmos}[{p}]"]
        ro1, ro2 = 1 / dev("x1", "gds"), 1 / dev("x2", "gds")
        row = {
            **{key: case[key] for key in
               ("id", "family", "corner", "temp_c", "rail_v", "full_scale_a")},
            "point": k, "out_v": node["out"], "gate_v": gate,
            "iout_a": -q["i(vout)"],
            "margin_source_v": node["mid"] - dev("x1", "vdss"),
            "margin_cascode_v": node["tail"] - node["mid"] - dev("x2", "vdss"),
            "margin_switch_v": node["out"] - node["tail"] - dev("x3", "vdss"),
            "gm_id_source": dev("x1", "gm") / abs(dev("x1", "ide")),
            "cascode_estimate_ohm": ro1 + ro2 + dev("x2", "gm") * ro1 * ro2,
            "r_tf_ohm": -1 / q["transfer_function"],
        }
        for name, nodes in dc_devices().items():
            for pair in PAIRS:
                a, b = pair_nodes(nodes, pair)
                row[f"v{pair}_{name}"] = abs(node[a] - node[b])
        if rows:
            prev = rows[-1]
            row["r_secant_ohm"] = (row["out_v"] - prev["out_v"]) / (
                row["iout_a"] - prev["iout_a"])
        else:
            row["r_secant_ohm"] = None
        if not all(math.isfinite(v) for v in row.values() if isinstance(v, float)):
            raise ValueError(f"point {k}: nonfinite value")
        rows.append(row)
    return rows


def parse_tran(text: str, case: dict, grid: dict) -> dict:
    parts = blocks(text, ("TIMES", "STRESS", "DONE"))
    if not parts or parts[0][0] != "TIMES" or parts[-1][0] != "DONE":
        raise ValueError("incomplete transient log")
    t = parts[0][1]
    tran = grid["tran"]
    half = tran["ramp_s"] / 2
    row = {key: case[key] for key in ("id", "family", "corner", "temp_c", "rail_v", "load")}
    for edge, start in enumerate(tran["edge_start_s"], 1):
        tp, tn, ref = t[f"t{edge}p"], t[f"t{edge}n"], start + half
        # Each crossing must belong to its own edge, not a glitch or a later one.
        if not all(start < x < start + 5e-9 for x in (tp, tn)):
            raise ValueError(f"edge {edge}: crossing outside its window")
        row[f"skew{edge}_s"] = abs(tp - tn)
        row[f"delay{edge}_s"] = max(tp, tn) - ref
    devices = tran_devices(grid["families"][case["family"]]["first_stage"])
    expected = {(d, p) for d, n in devices.items() for p in PAIRS
                if len(set(pair_nodes(n, p))) == 2}
    stress = {}
    for marker, values in parts[1:-1]:
        _, dev, pair = marker.split()
        [stress[dev, pair]] = values.values()
    if set(stress) != expected:
        raise ValueError("stress measurements incomplete")
    row["stress"] = {f"{d}:{p}": v for (d, p), v in sorted(stress.items())}
    return row


def reconcile(cases: list[dict], units: list[dict], read, grid: dict):
    """Match every requested case to one completed, fully parsed unit."""
    by_id: dict = {}
    for unit in units:
        by_id.setdefault(unit["id"], []).append(unit)
    dc_rows, tran_rows, failed = [], [], []
    for case in cases:
        got = by_id.pop(case["id"], [])
        try:
            if len(got) != 1:
                raise ValueError(f"{len(got)} results for this case")
            if got[0]["status"] != "pass":
                raise ValueError(f"unit status {got[0]['status']}")
            text = read(case["id"])
            if case["kind"] == "dc":
                dc_rows += parse_dc(text, case, grid)
            else:
                tran_rows.append(parse_tran(text, case, grid))
        except (ValueError, KeyError, ZeroDivisionError) as exc:
            failed.append({"id": case["id"], "reason": f"{type(exc).__name__}: {exc}"})
    failed += [{"id": i, "reason": "unexpected result"} for i in by_id]
    return dc_rows, tran_rows, failed


# --- recording -------------------------------------------------------------

def where(row: dict) -> str:
    text = f"{row['corner']}, {row['temp_c']} °C, {row['rail_v']:g} V"
    if "full_scale_a" in row:
        text += f", {row['full_scale_a'] * 1e3:.1f} mA, out {row['out_v']:.3f} V"
    else:
        text += f", load {row['load']}"
    return text


def summarize(dc_rows: list, tran_rows: list, grid: dict) -> dict:
    out = {}
    for fam in grid["families"]:
        dc = [r for r in dc_rows if r["family"] == fam]
        tr = [r for r in tran_rows if r["family"] == fam]
        if not dc or not tr:
            continue
        low = lambda k: min((r for r in dc if r[k] is not None), key=lambda r: r[k])
        high = lambda k: max(dc, key=lambda r: r[k])
        s = {"dc_points": len(dc), "tran_cases": len(tr)}
        for key in ("margin_source_v", "margin_cascode_v", "margin_switch_v",
                    "r_tf_ohm", "r_secant_ohm", "cascode_estimate_ohm"):
            r = low(key)
            s[key] = {"value": r[key], "at": where(r)}
        for key, pick in (("gate_v_min", min), ("gate_v_max", max)):
            r = pick(dc, key=lambda r: r["gate_v"])
            s[key] = {"value": r["gate_v"], "at": where(r)}
        r = high("gm_id_source")
        s["gm_id_source"] = {"value": r["gm_id_source"], "at": where(r)}
        # secant against the mean of the two endpoint small-signal conductances
        diffs = []
        for a, b in zip(dc, dc[1:]):
            if a["id"] == b["id"]:
                g = (1 / a["r_tf_ohm"] + 1 / b["r_tf_ohm"]) / 2
                diffs.append(abs(b["r_secant_ohm"] * g - 1))
        s["secant_vs_tf_max_rel"] = max(diffs)
        for key, label in (("skew", "skew_s"), ("delay", "delay_s")):
            r, edge = max(((r, e) for r in tr for e in (1, 2)),
                          key=lambda x: x[0][f"{key}{x[1]}_s"])
            s[label] = {"value": r[f"{key}{edge}_s"], "at": f"{where(r)}, edge {edge}"}
        s["stress_dc"] = {}
        s["stress_tran"] = {}
        for pair in PAIRS:
            value, dev, row = max(((r[f"v{pair}_{d}"], d, r) for r in dc for d in dc_devices()),
                                  key=lambda x: x[0])
            s["stress_dc"][pair] = {"value": value, "device": dev, "at": where(row)}
            found = [(v, k, r) for r in tr for k, v in r["stress"].items()
                     if k.endswith(":" + pair)]
            if not found:  # every driver source is tied to its bulk
                continue
            value, key, row = max(found, key=lambda x: x[0])
            s["stress_tran"][pair] = {"value": value, "device": key.split(":")[0], "at": where(row)}
        out[fam] = s
    return out


#: Volts. (process-spec limit, model-card threshold) per terminal pair.
#: None means the source states no figure for that pair.
LIMITS = {
    "lv": {"gs": (1.65, 1.6), "gd": (None, 1.6), "gb": (None, 1.6),
           "ds": (None, 1.5), "db": (None, 1.6), "sb": (None, 1.6)},
    "hv": {"gs": (3.3, 3.0), "gd": (None, 3.0), "gb": (None, 3.0),
           "ds": (None, 3.0), "db": (None, 1.6), "sb": (None, 1.6)},
}


def render_record(record_id: str, prov: dict, run: dict, summary: dict,
                  failed: list, requested: dict) -> str:
    complete = not failed
    lines = [
        f"# DR-0001 supply probe record {record_id}", "",
        f"Status: {'characterized' if complete else 'error'}", "",
        "Pre-layout probes with ideal bias and lumped gate loads. They compare the two",
        "supply candidates and do not qualify the implemented DAC.", "",
        "## Provenance", "",
        f"- PDK: IHP-Open-PDK {prov['pdk']['version']}, commit `{prov['pdk_commit']}`",
        f"- OSDI compiler: {prov['compiler']}; objects "
        + ", ".join(f"`{n}` `{h[:12]}`" for n, h in prov["osdi_sha256"].items()),
        f"- Simulator: {', '.join(run['engines'])} (engine version of every unit, from the report)",
        f"- Fixture revision: `{prov['fixture']['commit']}`"
        + (" (dirty)" if prov["fixture"]["dirty"] else ""),
        f"- Submission: `klt sim` deck list, backend `{run['backend']}`, job `{run['job_id']}`",
        f"- Model, OSDI and deck hashes: [`provenance.json`](../corners/{record_id}/provenance.json), "
        f"[`report.json.gz`](../corners/{record_id}/report.json.gz)", "",
        "## Coverage", "",
        "| Grid | Requested | Completed |", "|---|---:|---:|",
    ]
    for fam in requested:
        req, s = requested[fam], summary.get(fam, {})
        lines.append(f"| {fam.upper()} DC points | {req['dc_points']} | {s.get('dc_points', 0)} |")
        lines.append(f"| {fam.upper()} transient cases | {req['tran_cases']} | {s.get('tran_cases', 0)} |")
    lines += ["", f"Failed or missing cases: {len(failed)}."]
    lines += [f"- `{f['id']}`: {f['reason']}" for f in failed]
    lines += ["", "## Results", "", "Each cell is its own worst case over the grid.", ""]
    for fam, s in summary.items():
        lines += [f"### {fam.upper()}", "", "| Quantity | Value | Limiting condition |", "|---|---:|---|"]
        for key, label, scale, unit in (
            ("margin_source_v", "Minimum source V_DS − vdss", 1e3, "mV"),
            ("margin_cascode_v", "Minimum cascode V_DS − vdss", 1e3, "mV"),
            ("margin_switch_v", "Minimum on-switch V_DS − vdss", 1e3, "mV"),
            ("r_tf_ohm", "Minimum selected-unit dV/dI (`tf`)", 1e-6, "MΩ"),
            ("r_secant_ohm", "Minimum 5 mV sweep secant", 1e-6, "MΩ"),
            ("cascode_estimate_ohm", "Minimum two-transistor cascode estimate", 1e-6, "MΩ"),
            ("gm_id_source", "Largest source g_m/I_D", 1, "V⁻¹"),
            ("gate_v_min", "Lowest solved source gate bias", 1e3, "mV"),
            ("gate_v_max", "Highest solved source gate bias", 1e3, "mV"),
            ("skew_s", "Worst complementary crossing skew", 1e12, "ps"),
            ("delay_s", "Slowest driver propagation to 50%", 1e12, "ps"),
        ):
            v = s[key]
            lines.append(f"| {label} | {v['value'] * scale:.4g} {unit} | {v['at']} |")
        lines += ["", f"Largest relative difference between a secant and the mean `tf` conductance "
                  f"at its ends: {s['secant_vs_tf_max_rel']:.3%}.", "",
                  "Worst terminal-pair voltages. \"Over\" means above the figure in that column.", "",
                  "| Fixture | Pair | Peak | Device | Condition | Process spec | Model card |",
                  "|---|---|---:|---|---|---:|---:|"]
        for fixture, key in (("DC", "stress_dc"), ("transient", "stress_tran")):
            for pair, v in s[key].items():
                cells = ["—" if lim is None else
                         f"{lim:g} V{' **over**' if v['value'] > lim else ''}"
                         for lim in LIMITS[fam][pair]]
                lines.append(f"| {fixture} | \\|V_{pair.upper()}\\| | {v['value']:.3f} V | `{v['device']}` "
                             f"| {v['at']} | {cells[0]} | {cells[1]} |")
        lines.append("")
    lines += [
        "Limits are those DR-0001 cites: process spec §§2.1–2.6 (gate-source; LV at",
        "125 °C, HV at 27 °C) and the SOA thresholds on the model cards (LV drain-source:",
        "the card's 1.5 V modelling range). The DC gate-bias search is a solver step",
        "and is excluded from the stress figures. Every driver in the transient ties",
        "source to bulk, so |V_SB| is zero there by construction and has no row.", "",
        "## Raw evidence", "",
        f"In [`corners/{record_id}/`](../corners/{record_id}/): `request.json` and `grid.json` "
        "(the submitted grid), `logs.tar.gz`, `decks.tar.gz`, `dc_points.csv.gz` (one row per "
        "DC point) and `tran_cases.csv` (one row per transient case).", "",
    ]
    return "\n".join(lines)


def gz_write(path: Path, data: bytes) -> None:
    with open(path, "xb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as z:
        z.write(data)


def tar_gz(path: Path, members: dict) -> None:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name in sorted(members):
            info = tarfile.TarInfo(name)
            info.size = len(members[name])
            tar.addfile(info, io.BytesIO(members[name]))
    gz_write(path, buf.getvalue())


def csv_bytes(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]) if rows else ["id"], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def record(run_dir: Path) -> int:
    grid = load_grid()
    prov = json.loads((run_dir / "provenance.json").read_text())
    rep = json.loads((run_dir / "report.json").read_text())
    cases = dc_cases(grid) + tran_cases(grid)
    logs, engines = {}, set()
    versions = {u["id"]: u.get("engine_version") for u in rep["units"]}

    def read(case_id: str) -> str:
        path = run_dir / "out" / case_id / "stdout.bin"
        if not path.is_file():
            raise ValueError("no log")
        data = path.read_bytes()
        logs[case_id + ".log"] = data
        # Batch logs carry no banner; the report names each unit's engine.
        version = versions.get(case_id)
        major = toolchain.parse_ngspice_major(f"ngspice-{version}")
        if major is None or major < toolchain.load_pins()["ngspice_min_major"]:
            raise ValueError(f"ngspice version {version} does not meet the pin")
        engines.add(f"ngspice-{version}")
        return data.decode(errors="replace")

    dc_rows, tran_rows, failed = reconcile(cases, rep["units"], read, grid)
    requested = {
        fam: {"dc_points": sum(c["family"] == fam for c in dc_cases(grid)) * grid["dc"]["output_points"],
              "tran_cases": sum(c["family"] == fam for c in tran_cases(grid))}
        for fam in grid["families"]
    }
    summary = summarize(dc_rows, tran_rows, grid)
    remote = rep.get("environment", {}).get("remote") or {}
    run = {"engines": sorted(engines) or ["unknown"], "job_id": remote.get("job_id", "none"),
           "backend": "batch" if remote else "local"}

    record_id, bundle = report.reserve_record_id(HERE.parent.parent, HERE)
    (bundle / "request.json").write_bytes((run_dir / "request.json").read_bytes())
    (bundle / "grid.json").write_bytes((FIXTURES / "grid.json").read_bytes())
    (bundle / "provenance.json").write_bytes((run_dir / "provenance.json").read_bytes())
    gz_write(bundle / "report.json.gz", (run_dir / "report.json").read_bytes())
    tar_gz(bundle / "logs.tar.gz", logs)
    tar_gz(bundle / "decks.tar.gz",
           {f"{c['id']}.spice": (run_dir / f"{c['id']}.spice").read_bytes() for c in cases})
    gz_write(bundle / "dc_points.csv.gz", csv_bytes(dc_rows))
    # The two families have different devices, hence a union of stress columns.
    flat = [{**{k: v for k, v in r.items() if k != "stress"}, **r["stress"]} for r in tran_rows]
    columns = list(dict.fromkeys(k for r in flat for k in r))
    (bundle / "tran_cases.csv").write_bytes(csv_bytes(
        [{k: r.get(k, "") for k in columns} for r in flat]))
    (bundle / "summary.json").write_text(json.dumps(
        {"requested": requested, "summary": summary, "failed": failed}, indent=1) + "\n")
    records = HERE / report.RECORDS_DIR
    records.mkdir(exist_ok=True)
    path = records / f"{record_id}.md"
    with open(path, "x") as f:
        f.write(render_record(record_id, prov, run, summary, failed, requested))
    report.finalize_bundle(bundle)
    print(path)
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("render", "record"))
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    if args.command == "render":
        render(args.run_dir.resolve())
        return 0
    return record(args.run_dir.resolve())


if __name__ == "__main__":
    sys.exit(main())
