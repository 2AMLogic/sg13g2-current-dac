"""Render, grade and record the clock-to-gate skew grid.

    python3 -m sim.clock_skew.run render <dir>
    klt sim --batch-set <dir>/*.request.json -o <dir>/out --wait-for-capacity 600
    python3 -m sim.clock_skew.run record <dir>
"""
import argparse
import csv
import datetime
import gzip
import hashlib
import io
import json
import math
import subprocess
import tarfile
from itertools import product
from pathlib import Path

from sim.clock_skew import bench, decoder
from sim.harness.pdk import find_pdk

HERE = Path(__file__).resolve().parent
PROCESSES = [f"mos_{c}" for c in ("tt", "ss", "ff", "sf", "fs")]
TEMPERATURES = [-40, 27, 125]
RAILS = [1.08, 1.20, 1.32]
LIMIT_S = 100e-12
# Sample walk[0] twice, then launch each change one edge after capture.
FIRST_LAUNCH = 3
# The fleet refuses a job bound above 3600 s. One point per job gives each
# transient the whole bound.
BATCH = {"max_units_per_job": 1, "job_timeout_s": 3600}


def render(out):
    out.mkdir(parents=True)
    pdk = find_pdk()
    texts = bench.netlist_schematics(out, pdk)
    for name, walk in bench.walks().items():
        (out / f"{name}.spice").write_text(bench.testbench(walk, texts, pdk))
        request = bench.request(f"{name}.spice", walk, PROCESSES, TEMPERATURES, RAILS)
        request["batch"] = dict(BATCH)
        (out / f"{name}.request.json").write_text(json.dumps(request, indent=1) + "\n")


def read_crossings(corner):
    expected = set(bench.gate_names()) | {f"d{g}" for g in bench.GROUPS} | {"ck"}
    found, problems, crossings = set(), [], {}
    for item in corner.get("measurements", []):
        name = item["name"]
        if name in found or name not in expected:
            problems.append(f"{name}: duplicate or unexpected measurement")
            continue
        found.add(name)
        series = item.get("crossings") or {}
        times, edges = series.get("times"), series.get("edges")
        directions = {"rise"} if name == "ck" else {"rise", "fall"}
        if (item.get("status", "pass") != "pass" or series.get("truncated") is not False
                or not isinstance(times, list) or not isinstance(edges, list)
                or len(times) != len(edges)
                or any(not isinstance(t, (int, float)) or not math.isfinite(t) or t < 0 for t in times)
                or any(direction not in directions for direction in edges)):
            problems.append(f"{name}: unresolved")
            continue
        events = list(zip(times, edges))
        if any(a[0] >= b[0] or (name != "ck" and a[1] == b[1])
               for a, b in zip(events, events[1:])):
            problems.append(f"{name}: inconsistent crossing sequence")
            continue
        crossings[name] = events

    missing = expected - found
    if missing:
        problems.append(f"missing {len(missing)} measurements: {', '.join(sorted(missing)[:4])}")
    return crossings, problems


def score_unit(walk, corner):
    """Grade captures and collect the last crossing of each changing gate."""
    crossings, problems = read_crossings(corner)
    margin, capture_problems = decoder.grade(walk, crossings)
    problems.extend(capture_problems)

    events = {}
    for gate in bench.gate_names():
        for time, direction in crossings.get(gate, []):
            index = int((time - bench.EDGE0) // bench.PERIOD)
            events.setdefault((index, gate), []).append((time - bench.edge(index), direction))

    rows = []
    # Edges 0 and 1 allow reset-free startup. Check the quiet edge 2 too.
    for index in range(FIRST_LAUNCH - 1, len(walk) + 2):
        i = index - FIRST_LAUNCH
        old, new = (walk[i], walk[i + 1]) if i >= 0 else (walk[0], walk[0])
        before, after = bench.enables(old), bench.enables(new)
        times, valid = {}, True
        for group in bench.GROUPS:
            step = after[group] - before[group]
            for side, sign in (("gp", 1), ("gm", -1)):
                gate = f"{side}{group}"
                seen = events.pop((index, gate), [])
                want = {0: None, 1: "rise", -1: "fall"}[step * sign]
                good = (not seen if want is None
                        else len(seen) % 2 == 1 and seen[-1][1] == want)
                if not good:
                    problems.append(f"{old}->{new} {gate}: expected {want or 'quiet'}, "
                                    f"saw {[direction for _, direction in seen]}")
                    valid = False
                elif want:
                    times[gate] = seen[-1][0]
        if i >= 0 and valid and times:
            rows.append(dict(old=old, new=new, times=times))
    late = sorted(key for key in events if key[0] >= FIRST_LAUNCH - 1)
    if late:
        problems.append(f"crossings outside the launched edges: {late[:4]}")
    return rows, margin, problems


def skew(times):
    return max(times.values()) - min(times.values())


def grade_point(walks, corners, evidence_errors=()):
    """Publish PASS only after all gate, D and deck evidence agrees."""
    rows, margins, problems = [], [], list(evidence_errors)
    for name, walk in walks.items():
        corner = corners.get(name)
        if corner is None or corner.get("status") != "pass":
            status = corner.get("status") if corner else "point missing"
            problems.append(f"{name}: {status}")
            continue
        found, margin, bad = score_unit(walk, corner)
        rows.extend(row | {"walk": name} for row in found)
        if margin is not None:
            margins.append(margin)
        problems.extend(f"{name}: {p}" for p in bad)

    measured = {(r["old"], r["new"]) for r in rows}
    direct = len(set(bench.REQUIRED) & measured)
    if direct != len(bench.REQUIRED):
        problems.append(f"{len(bench.REQUIRED) - direct} required transitions unresolved")
    result = dict(direct=direct, problems=problems, rows=rows,
                  d_margin=min(margins, default=None))
    if rows:
        worst = max(rows, key=lambda r: skew(r["times"]))
        first, last = (f(worst["times"], key=worst["times"].get) for f in (min, max))
        result.update(worst_skew=skew(worst["times"]), worst=(worst["old"], worst["new"]),
                      earliest_gate=first, latest_gate=last,
                      earliest=worst["times"][first], latest=worst["times"][last])
    if result.get("worst_skew", 0) > LIMIT_S:
        result["verdict"] = "FAIL"
    else:
        result["verdict"] = "ERROR" if problems else "PASS"
    return result


def point_key(corner):
    return corner["process"], corner["temperature_c"], corner["supply_v"]["vdd"]


def grid(corners):
    return product(corners["process"], corners["temperature_c"], corners["supply_v"]["vdd"])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified_hash(report, corner, expected):
    env = report.get("environment", {})
    if env.get("netlist_sha256") != expected:
        return False
    remote = env.get("remote")
    if not remote:
        return env.get("backend", {}).get("resolved") not in ("batch", "remote")
    # Batch aggregates inherit the top-level environment from one worker.
    # Bind each corner to its own worker receipt, including resumed shards.
    jobs = remote.get("fleet") or remote.get("shards") or [remote]
    job_id = corner.get("job_id")
    return any(
        (job.get("job_id") == job_id if job_id else len(jobs) == 1)
        and job.get("netlist_closure_verified_by") == "worker"
        and job.get("runner_netlist_closure") == [{"sha256": expected}]
        for job in jobs if job
    )


def load_reports(out, walks, inputs):
    reports, corners, errors = {}, {}, {}
    expected_points = set(product(PROCESSES, TEMPERATURES, RAILS))
    hashes = {walk: digest(inputs[f"{walk}.spice"]) for walk in walks}
    for path in sorted((out / "out").glob("*/report.json")):
        name = path.parent.name
        walk = name.split("__", 1)[0]
        if walk not in walks:
            continue
        netlist = f"{walk}.spice"
        request_name = f"{name}.request.json"
        report = json.loads(path.read_text())
        reports[name] = report
        if request_name not in inputs:
            for key in expected_points:
                errors.setdefault(key, []).append(f"{name}: request missing")
            continue

        request = json.loads(inputs[request_name])
        requested = set(grid(request["corners"]))
        expected = hashes[walk]
        claimed = report.get("environment", {}).get("netlist_sha256")
        for corner in report.get("corners", []):
            key = point_key(corner)
            if key not in expected_points:
                raise ValueError(f"{name}: unexpected PVT point {key}")
            if key not in requested or request.get("netlist") != netlist:
                errors.setdefault(key, []).append(f"{name}: report does not match request")
                continue
            if claimed is not None and claimed != expected:
                errors.setdefault(key, []).append(f"{name}: worker netlist SHA-256 mismatch")
                continue
            per_point = corners.setdefault(key, {})
            previous = per_point.get(walk, {})
            if corner.get("status") == "pass":
                if not verified_hash(report, corner, expected):
                    errors.setdefault(key, []).append(f"{name}: worker netlist SHA-256 mismatch or missing")
                    continue
                if previous.get("status") == "pass":
                    errors.setdefault(key, []).append(f"{name}: duplicate passing evidence")
                    continue
                per_point[walk] = corner
            elif not previous:
                per_point[walk] = corner
    return reports, corners, errors


def write_transitions(path, graded):
    with gzip.GzipFile(path, "wb", mtime=0) as stream:
        with io.TextIOWrapper(stream, encoding="utf-8", newline="") as text:
            writer = csv.writer(text, lineterminator="\n")
            writer.writerow(["process", "temp_c", "vdd", "walk", "old", "new", "skew_ps",
                             "earliest_gate", "earliest_ps", "latest_gate", "latest_ps"])
            for point, grade in graded.items():
                for row in grade["rows"]:
                    times = row["times"]
                    first, last = min(times, key=times.get), max(times, key=times.get)
                    writer.writerow([*point, row["walk"], row["old"], row["new"], ps(skew(times)),
                                     first, ps(times[first]), last, ps(times[last])])


def ps(value):
    return f"{value * 1e12:.2f}" if value is not None else ""


def write_points(path, graded):
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["process", "temp_c", "vdd", "verdict", "worst_skew_ps", "old", "new",
                         "earliest_gate", "earliest_ps", "latest_gate", "latest_ps",
                         "min_d_to_ck_ps", "direct", "problems"])
        for point, g in graded.items():
            writer.writerow([*point, g["verdict"], ps(g.get("worst_skew")), *g.get("worst", ("", "")),
                             g.get("earliest_gate", ""), ps(g.get("earliest")),
                             g.get("latest_gate", ""), ps(g.get("latest")), ps(g["d_margin"]),
                             g["direct"], "; ".join(g["problems"])])


def record(out, note):
    walks = bench.walks()
    # Read the decks once. The bytes used to verify reports are the same
    # bytes written to the archive, even if a deck on disk changes later.
    inputs = {path.name: path.read_bytes() for path in
              sorted(out.glob("*.spice")) + sorted(out.glob("*.request.json"))}
    reports, corners, errors = load_reports(out, walks, inputs)
    graded = {p: grade_point(walks, corners.get(p, {}), errors.get(p, []))
              for p in product(PROCESSES, TEMPERATURES, RAILS)}
    commit = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=HERE,
                            check=True, capture_output=True, text=True).stdout.strip()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-{commit}"
    folder = HERE / "records" / name
    folder.mkdir(parents=True)

    write_points(folder / "points.csv", graded)
    write_transitions(folder / "transitions.csv.gz", graded)
    with tarfile.open(folder / "netlists.tar.gz", "w:gz") as archive:
        for filename, data in inputs.items():
            info = tarfile.TarInfo(filename)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    with gzip.GzipFile(folder / "reports.json.gz", "wb", mtime=0) as handle:
        handle.write(json.dumps(reports).encode())

    pdk = find_pdk()
    provenance = dict(
        netlist_sha256={filename: digest(data) for filename, data in inputs.items()},
        pdk_local=pdk.provenance() | {"path": "$PDK_ROOT/$PDK"},
        model_sha256={p.name: digest(p.read_bytes()) for p in sorted(
            (pdk.path / "libs.tech/ngspice/models").glob("*moslv*"))
            + [pdk.path / pdk.model_lib_rel]},
        klt_client=subprocess.run(["klt", "--version"], capture_output=True,
                                  text=True, check=True).stdout.strip(),
        worker={n: {k: r.get("environment", {}).get(k) for k in (
            "engine_version", "models_lib_sha256", "netlist_sha256", "pdk", "remote")}
            for n, r in reports.items()})
    (folder / "provenance.json").write_text(json.dumps(provenance, indent=1) + "\n")
    (out / "points.csv").write_bytes((folder / "points.csv").read_bytes())
    counts = {v: sum(g["verdict"] == v for g in graded.values())
              for v in ("PASS", "FAIL", "ERROR")}
    (HERE / "records" / f"{name}.md").write_text(render_record(name, graded, counts, note))
    print(name, counts)
    return counts


def render_record(name, graded, counts, note):
    lines = [f"# Pre-layout clock-to-gate skew · {name}", "",
             "Pre-layout schematic evidence with ideal interconnect and supplies, "
             "and local mismatch disabled. The skew limit is 100 ps across both gate "
             "polarities. [Target spec §1](../../../spec/target-spec.md#1-pins-clock-and-qualification-corners)", "",
             f"**{counts['PASS']} PASS, {counts['FAIL']} FAIL, {counts['ERROR']} ERROR/incomplete** "
             f"of {len(graded)} PVT points."]
    if note:
        lines.extend(("", note))

    lines += ["", "## Results at every point", "",
              "Gate times are relative to the launching macro clock's rising 50% crossing. "
              "D-to-CK is the shortest observed time from a D crossing to the buffered "
              "capture clock's rising 50% crossing. It is a waveform measurement.",
              "", "| Process | °C | V | Verdict | Skew (ps) | Change | Earliest gate (ps) | "
              "Latest gate (ps) | D-to-CK (ps) | Required changes |",
              "|---|---:|---:|---|---:|---|---|---|---:|---:|"]
    for (process, temperature, vdd), g in graded.items():
        header = f"| {process} | {temperature} | {vdd:.2f} | {g['verdict']} |"
        coverage = f"{g['direct']}/{len(bench.REQUIRED)}"
        if "worst_skew" not in g:
            lines.append(f"{header} | | | | | {coverage} |")
            continue
        lines.append(
            f"{header} {ps(g['worst_skew'])} | {g['worst'][0]} → {g['worst'][1]} | "
            f"{g['earliest_gate']} ({ps(g['earliest'])}) | {g['latest_gate']} ({ps(g['latest'])}) | "
            f"{ps(g['d_margin'])} | {coverage} |")

    lines += [
        "", "## Evidence and replay", "",
        "The [bench](../README.md) exercises every required change through the full mapped "
        "decoder and all 67 clocked drivers with their loads. The table covers the measured "
        "vectors listed in the archive.", "",
        f"[Per-point results and errors]({name}/points.csv) · "
        f"[Measured transitions]({name}/transitions.csv.gz) · "
        f"[Netlists and requests]({name}/netlists.tar.gz) · [Worker reports]({name}/reports.json.gz) · "
        f"[Hashes and toolchain]({name}/provenance.json)", "",
        "Use the pinned toolchain and [replay commands](../README.md#replay).", ""]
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
        counts = record(args.directory, args.note)
        return int(bool(counts["FAIL"] or counts["ERROR"]))


if __name__ == "__main__":
    raise SystemExit(main())
