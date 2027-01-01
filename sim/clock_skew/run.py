"""Render, grade and record the clock-to-gate skew grid.

    python3 -m sim.clock_skew.run render <dir>    # netlists and klt sim requests
    klt sim --batch-set <dir>/*.request.json -o <dir>/out --wait-for-capacity 600
    python3 -m sim.clock_skew.run record <dir>    # append-only record under records/
"""
import argparse
import csv
import datetime
import gzip
import hashlib
import json
import shutil
import subprocess
import tarfile
from pathlib import Path

from sim.clock_skew import bench, decoder
from sim.harness.pdk import find_pdk

HERE = Path(__file__).resolve().parent
PROCESSES = [f"mos_{c}" for c in ("tt", "ss", "ff", "sf", "fs")]
TEMPERATURES = [-40, 27, 125]
RAILS = [1.08, 1.20, 1.32]
LIMIT_S = 100e-12
# Launching edge of walk transition i (walk[i] -> walk[i+1]) is edge i + 3:
# walk[0] is sampled twice to initialise, then one retiming edge.
FIRST_LAUNCH = 3


def render(out):
    out.mkdir(parents=True)
    pdk = find_pdk()
    texts = bench.netlist_schematics(out, pdk)
    for name, walk in bench.walks().items():
        (out / f"{name}.spice").write_text(bench.testbench(walk, texts, pdk))
        request = bench.request(f"{name}.spice", walk, PROCESSES, TEMPERATURES, RAILS)
        request["batch"] = {"max_units_per_job": 23, "job_timeout_s": 3600}
        request["options"]["max_workers"] = 16
        (out / f"{name}.request.json").write_text(json.dumps(request, indent=1) + "\n")
    render_decoder(out, pdk)


def render_decoder(out, pdk):
    (out / "decoder.spice").write_text(decoder.testbench(pdk))
    request = decoder.request("decoder.spice", PROCESSES, TEMPERATURES, RAILS)
    request["batch"] = {"max_units_per_job": 15, "job_timeout_s": 3600}
    (out / "decoder.request.json").write_text(json.dumps(request, indent=1) + "\n")


def score_unit(walk, corner):
    """Every launched transition of one walk at one PVT point.

    Returns (rows, problems). A row is a transition with its changing gates'
    last 50 % crossings, relative to the launching clock edge. Any missing,
    extra or wrong-direction crossing is a problem, never a number.
    """
    groups = bench.classes(walk)
    problems = []
    events = {}            # (edge, gate) -> [(time, direction)]
    for entry in corner.get("measurements", []):
        gate, direction = entry["name"].rsplit("_", 1)
        series = entry.get("crossings")
        if series is None or series.get("truncated"):
            problems.append(f"{entry['name']}: unresolved")
            continue
        for time in series["times"]:
            edge = int((time - bench.EDGE0) // bench.PERIOD)
            events.setdefault((edge, gate), []).append((time - bench.edge(edge), direction))
    expected_names = {f"{g}_{d}" for g in bench.gate_names(walk) for d in ("rise", "fall")}
    if expected_names != {m["name"] for m in corner.get("measurements", [])}:
        problems.append("measurement set incomplete")
    rows = []
    # Edges 0 and 1 settle the initial state; from edge 2 on every crossing counts.
    for edge in range(2, len(walk) + 2):
        index = edge - FIRST_LAUNCH
        old, new = (walk[index], walk[index + 1]) if index >= 0 else (walk[0], walk[0])
        times = {}
        for group in groups:
            step = bench.enables(new)[group] - bench.enables(old)[group]
            for side, sign in (("gp", 1), ("gm", -1)):
                gate = f"{side}{group}"
                seen = sorted(events.pop((edge, gate), []))
                want = {0: None, 1: "rise", -1: "fall"}[step * sign]
                if want is None:
                    if seen:
                        problems.append(f"{old}->{new} {gate}: quiet gate crossed {len(seen)}x")
                elif len(seen) % 2 != 1 or seen[-1][1] != want:
                    problems.append(f"{old}->{new} {gate}: expected a {want}, saw "
                                    f"{[d for _, d in seen]}")
                else:
                    times[gate] = seen[-1][0]
        if index >= 0 and times:
            rows.append(dict(old=old, new=new, times=times))
    late = [key for key in events if key[0] >= 2]
    if late:
        problems.append(f"crossings outside the launched edges: {sorted(late)[:4]}")
    return rows, problems


def switch_class(old, new):
    """What determines the crossings of a change in this pre-layout circuit:
    the direction of each binary bit and how many unary groups rise or fall."""
    a, b = bench.enables(old), bench.enables(new)
    return (tuple(b[i] - a[i] for i in range(63, 67)),
            sum(b[i] > a[i] for i in range(63)), sum(b[i] < a[i] for i in range(63)))


def skew(times):
    return max(times.values()) - min(times.values())


def grade_point(walks, corners):
    """Verdict at one PVT point from the walks' corner entries."""
    rows, problems = [], []
    for name, walk in walks.items():
        corner = corners.get(name)
        if corner is None:
            problems.append(f"{name}: point missing")
            continue
        if corner["status"] != "pass":
            problems.append(f"{name}: simulator status {corner['status']}")
        found, bad = score_unit(walk, corner)
        for row in found:
            row["walk"] = name
        rows += found
        problems += [f"{name}: {p}" for p in bad]
    measured = {(r["old"], r["new"]) for r in rows}
    direct = [v for v in bench.REQUIRED if v in measured]
    bounded = [v for v in bench.REQUIRED if v not in measured]
    result = dict(direct=len(direct), bounded=len(bounded), problems=problems, rows=rows)
    by_class = {switch_class(*v) for v in measured}
    missing = [v for v in bounded if switch_class(*v) not in by_class]
    if missing:
        problems.append(f"{len(missing)} required changes have no measured class")
    if not rows:
        result["verdict"] = "ERROR"
        return result
    worst = max(rows, key=lambda r: skew(r["times"]))
    first, last = (f(worst["times"], key=worst["times"].get) for f in (min, max))
    # Conservative bound for the changes covered by symmetry: the span over every
    # measured change of their class, pooling each group's crossings by role.
    bounds = {}
    for row in rows:
        key = switch_class(row["old"], row["new"])
        low, high = min(row["times"].values()), max(row["times"].values())
        old_low, old_high = bounds.get(key, (low, high))
        bounds[key] = (min(low, old_low), max(high, old_high))
    class_bound = max((bounds[switch_class(*v)][1] - bounds[switch_class(*v)][0]
                       for v in bounded if switch_class(*v) in bounds), default=0.0)
    every = [t for r in rows for t in r["times"].values()]
    result.update(worst_skew=skew(worst["times"]), worst=(worst["old"], worst["new"]),
                  earliest_gate=first, latest_gate=last,
                  earliest=worst["times"][first], latest=worst["times"][last],
                  class_bound=class_bound, pooled_span=max(every) - min(every))
    if max(result["worst_skew"], class_bound) > LIMIT_S:
        result["verdict"] = "FAIL"
    elif problems:
        result["verdict"] = "ERROR"
    else:
        result["verdict"] = "PASS"
    return result


def gate_label(gate):
    group = int(gate[2:])
    name = f"unary {group}" if group < 63 else f"binary {group - 63}"
    return f"{gate[:2].upper()} {name}"


def load_reports(out):
    reports, corners = {}, {}
    for name in bench.walks():
        report = json.loads((out / "out" / name / "report.json").read_text())
        reports[name] = report
        for corner in report.get("corners", []):
            key = (corner["process"], corner["temperature_c"],
                   round(corner["supply_v"]["vdd"], 2))
            corners.setdefault(key, {})[name] = corner
    return reports, corners


def load_decoder(out):
    """Reports of every ``out/decoder*`` request and the passing points' delays."""
    reports, points = {}, {}
    for path in sorted((out / "out").glob("decoder*/report.json")):
        reports[path.parent.name] = report = json.loads(path.read_text())
        for corner in report.get("corners", []):
            if corner["status"] == "pass":
                key = (corner["process"], corner["temperature_c"],
                       round(corner["supply_v"]["vdd"], 2))
                points[key] = decoder.grade(corner)
    return reports, points


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(out, note):
    walks = bench.walks()
    reports, corners = load_reports(out)
    points = [(p, t, v) for p in PROCESSES for t in TEMPERATURES for v in RAILS]
    graded = {point: grade_point(walks, corners.get(point, {})) for point in points}
    decoder_reports, delays = load_decoder(out)
    check = out / "check" / "check.json"
    commit = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=HERE,
                            check=True, capture_output=True, text=True).stdout.strip()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-{commit}"
    folder = HERE / "records" / name
    folder.mkdir(parents=True)

    with (folder / "points.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["process", "temp_c", "vdd", "verdict", "worst_skew_ps", "old", "new",
                         "earliest_gate", "earliest_ps", "latest_gate", "latest_ps",
                         "class_bound_ps", "pooled_span_ps", "direct", "bounded", "problems"])
        for point, g in graded.items():
            head = [*point, g["verdict"]]
            if "worst_skew" not in g:
                writer.writerow(head + [""] * 9 + [g["direct"], g["bounded"],
                                                   "; ".join(g["problems"])])
                continue
            writer.writerow(head + [
                f"{g['worst_skew'] * 1e12:.2f}", *g["worst"], g["earliest_gate"],
                f"{g['earliest'] * 1e12:.2f}", g["latest_gate"], f"{g['latest'] * 1e12:.2f}",
                f"{g['class_bound'] * 1e12:.2f}", f"{g['pooled_span'] * 1e12:.2f}",
                g["direct"], g["bounded"], "; ".join(g["problems"])])

    with gzip.GzipFile(folder / "transitions.csv.gz", "wb", mtime=0) as handle:
        lines = ["process,temp_c,vdd,walk,old,new,skew_ps,earliest_gate,earliest_ps,"
                 "latest_gate,latest_ps"]
        for point, g in graded.items():
            for row in g["rows"]:
                t = row["times"]
                first, last = min(t, key=t.get), max(t, key=t.get)
                lines.append(",".join(map(str, [
                    *point, row["walk"], row["old"], row["new"], f"{skew(t) * 1e12:.2f}",
                    first, f"{t[first] * 1e12:.2f}", last, f"{t[last] * 1e12:.2f}"])))
        handle.write(("\n".join(lines) + "\n").encode())

    with (folder / "decoder.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["process", "temp_c", "vdd", "code_to_d_ps", "problems"])
        for point in points:
            if point in delays:
                worst, bad = delays[point]
                writer.writerow([*point, f"{worst * 1e12:.1f}", "; ".join(bad[:5])])
            else:
                writer.writerow([*point, "", "not simulated"])
    if check.is_file():
        shutil.copy(check, folder / "check.json")

    netlists = {}
    with tarfile.open(folder / "netlists.tar.gz", "w:gz") as archive:
        for path in sorted(out.glob("*.spice")) + sorted(out.glob("*.request.json")):
            archive.add(path, path.name)
            netlists[path.name] = sha256(path)
    with gzip.GzipFile(folder / "reports.json.gz", "wb", mtime=0) as handle:
        handle.write(json.dumps(reports | decoder_reports).encode())

    pdk = find_pdk()
    environment = {n: r.get("environment", {}) for n, r in (reports | decoder_reports).items()}
    provenance = dict(
        netlist_sha256=netlists, pdk_local=pdk.provenance() | {"path": "$PDK_ROOT/$PDK"},
        model_sha256={p.name: sha256(p) for p in sorted(
            (pdk.path / "libs.tech/ngspice/models").glob("*moslv*"))
            + [pdk.path / pdk.model_lib_rel]},
        klt_client=subprocess.run(["klt", "--version"], capture_output=True,
                                  text=True, check=True).stdout.strip(),
        worker={n: {k: e.get(k) for k in (
            "engine_version", "models_lib_sha256", "netlist_sha256", "pdk", "remote")}
            for n, e in environment.items()})
    (folder / "provenance.json").write_text(json.dumps(provenance, indent=1) + "\n")
    shutil.copy(folder / "points.csv", out / "points.csv")
    (HERE / "records" / f"{name}.md").write_text(render_record(
        name, graded, provenance, note, delays,
        json.loads(check.read_text()) if check.is_file() else None))
    print(name, {v: sum(g["verdict"] == v for g in graded.values())
                 for v in ("PASS", "FAIL", "ERROR")})


def render_record(name, graded, provenance, note, delays, check):
    counts = {v: sum(g["verdict"] == v for g in graded.values())
              for v in ("PASS", "FAIL", "ERROR")}
    scored = {p: g for p, g in graded.items() if "worst_skew" in g}
    lines = [f"# Pre-layout clock-to-gate skew · {name}", ""]
    lines += [f"**Pre-layout** schematic evidence: ideal interconnect and supplies, no extracted "
              f"parasitics, local mismatch disabled. Limit: 100 ps "
              f"([target spec §1](../../../spec/target-spec.md#1-pins-clock-and-qualification-corners)). "
              f"Of 45 PVT points {counts['PASS']} PASS, {counts['FAIL']} FAIL, "
              f"{counts['ERROR']} ERROR/incomplete."]
    if scored:
        point, g = max(scored.items(), key=lambda item: item[1]["worst_skew"])
        lines[-1] += (f" The largest measured skew is **{g['worst_skew'] * 1e12:.1f} ps** at "
                      f"{point[0]}, {point[1]} °C, {point[2]:.2f} V "
                      f"({g['worst'][0]} → {g['worst'][1]}).")
    if note:
        lines += ["", note]
    lines += ["", "## Decoder data path", ""]
    if delays:
        point, (worst, _) = max(delays.items(), key=lambda item: item[1][0])
        bad = sum(bool(p) for _, p in delays.values())
        lines.append(
            f"The [full decoder logic](../decoder.py) was run over the 368 changes at "
            f"{len(delays)} of 45 points; {45 - len(delays)} are not simulated. The largest "
            f"code-to-D delay is **{worst * 1e12:.0f} ps** at {point[0]}, {point[1]} °C, "
            f"{point[2]:.2f} V, against the 1000 ps data setup (flip-flop setup time comes out "
            f"of the remainder, clock buffer delay adds to it). Points with a wrong final level: "
            f"{bad}. [Per-point delays]({name}/decoder.csv).")
    else:
        lines.append("Not simulated.")
    if check:
        lines += ["", "## Bench checks", "",
                  f"At {check['point']} on the walk {check['walk']}, against separately "
                  f"instantiated groups the merged bench moves no crossing by more than "
                  f"{check['merge_max_crossing_difference_ps']:.2f} ps; reducing the maximum "
                  f"timestep from 100 ps to 10 ps moves none by more than "
                  f"{check['timestep_max_crossing_difference_ps']:.2f} ps "
                  f"([values]({name}/check.json))."]
    lines += ["", "## Results at every point", "",
              "Times are from the launching macro `clk` 50 % edge to the gate's last 50 %-rail "
              "crossing. *Class bound* is the largest span over the changes covered by symmetry.",
              "", "| Process | °C | V | Verdict | Skew (ps) | Change | Earliest gate (ps) | "
              "Latest gate (ps) | Class bound (ps) | Direct + bounded |",
              "|---|---:|---:|---|---:|---|---|---|---:|---|"]
    for point, g in graded.items():
        cover = f"{g['direct']} + {g['bounded']}"
        if "worst_skew" not in g:
            lines.append(f"| {point[0]} | {point[1]} | {point[2]:.2f} | {g['verdict']} | | | | | | {cover} |")
            continue
        lines.append(
            f"| {point[0]} | {point[1]} | {point[2]:.2f} | {g['verdict']} | "
            f"{g['worst_skew'] * 1e12:.1f} | {g['worst'][0]} → {g['worst'][1]} | "
            f"{gate_label(g['earliest_gate'])}: {g['earliest'] * 1e12:.0f} | "
            f"{gate_label(g['latest_gate'])}: {g['latest'] * 1e12:.0f} | "
            f"{g['class_bound'] * 1e12:.1f} | {cover} |")
    problems = [f"- {p[0]}, {p[1]} °C, {p[2]:.2f} V: {'; '.join(g['problems'][:6])}"
                for p, g in graded.items() if g["problems"]]
    if problems:
        lines += ["", "## Errors and unresolved items", "", *problems]
    jobs = []
    for walk, facts in provenance["worker"].items():
        remote = facts.get("remote") or {}
        ids = (remote.get("job_ids")
               or [j["job_id"] for j in remote.get("fleet") or remote.get("shards") or [] if j]
               or [remote.get("job_id")])
        ids = [i for i in ids if i] or ["not echoed by the resumed report"]
        jobs.append(f"- `{walk}`: netlist SHA-256 `{provenance['netlist_sha256'][walk.split('_')[0] + '.spice']}`, "
                    f"ngspice {facts.get('engine_version')}, job(s) {', '.join(map(str, ids))}")
    lines += [
        "", "## Method and coverage", "",
        "[The bench](../README.md) describes the circuit, the stimulus and the class argument. "
        "All crossings of every simulated gate are checked against the expected logic: a missing, "
        "extra or wrong-direction crossing is an error. No claim is made for legal changes "
        "outside the 368 §1 transitions.", "",
        f"[Per-point table]({name}/points.csv) · [every measured transition]({name}/transitions.csv.gz) · "
        f"[netlists and requests]({name}/netlists.tar.gz) · [klt reports]({name}/reports.json.gz) · "
        f"[hashes and environment]({name}/provenance.json)", "",
        "## Provenance", "",
        f"IHP Open PDK v0.3.0 install of {provenance['pdk_local']['variant']} (not a Git checkout; "
        f"model SHA-256 values are in the provenance file); client {provenance['klt_client']}.", "", *jobs, "",
        "## Replay", "", "```sh",
        "export PDK_ROOT=<pdk root> PDK=ihp-sg13g2",
        "python3 -m sim.clock_skew.run render sim/clock_skew/_build/run",
        "klt sim --batch-set sim/clock_skew/_build/run/*.request.json \\",
        "  -o sim/clock_skew/_build/run/out --wait-for-capacity 600",
        "python3 -m sim.clock_skew.run record sim/clock_skew/_build/run", "```", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("render", "record"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--note", default="", help="paragraph added to the record")
    args = parser.parse_args()
    if args.action == "render":
        render(args.directory)
    else:
        record(args.directory, args.note)


if __name__ == "__main__":
    main()
