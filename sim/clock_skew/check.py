"""Single-corner checks of the reduced bench: group merging and timestep.

    python3 -m sim.clock_skew.check <dir>

Runs a short walk three times at ss / -40 C / 1.08 V on this host: merged
groups; the same walk with unary groups 0, 1 and 62 and one 60-group remainder
instantiated separately; and merged groups with a 10 ps maximum timestep.
Prints the largest difference of any crossing and of any change's skew.
"""
import json
import subprocess
import sys
from pathlib import Path

from sim.clock_skew import bench, run
from sim.harness.pdk import find_pdk

WALK = [0, 1023, 0, 15, 16]


def simulate(folder, texts, pdk, groups=None, tmax="100p"):
    folder.mkdir()
    (folder / "tb.spice").write_text(bench.testbench(WALK, texts, pdk, groups))
    request = bench.request("tb.spice", WALK, ["mos_ss"], [-40], [1.08], tmax, groups)
    (folder / "request.json").write_text(json.dumps(request))
    subprocess.run(["klt", "sim", str(folder / "request.json"), "--backend", "local",
                    "-o", str(folder / "out"), "--report-out", str(folder / "report.json"),
                    "--format", "json"], check=True, stdout=subprocess.DEVNULL)
    return json.loads((folder / "report.json").read_text())["corners"][0]


def crossings(corner):
    """{(gate, direction): times after the initialisation edges}."""
    out = {}
    for entry in corner["measurements"]:
        gate, direction = entry["name"].rsplit("_", 1)
        out[gate, direction] = [t for t in entry["crossings"]["times"] if t > bench.edge(2)]
    return out


def compare(base, other, representative):
    """Largest crossing-time difference; ``representative`` maps other -> base gate."""
    worst = 0.0
    for (gate, direction), times in other.items():
        reference = base[representative.get(gate, gate), direction]
        if len(times) != len(reference):
            raise ValueError(f"{gate} {direction}: different number of crossings")
        worst = max([worst, *(abs(a - b) for a, b in zip(times, reference))])
    return worst


def skews(series):
    per_edge = {}
    for times in series.values():
        for t in times:
            per_edge.setdefault(int((t - bench.EDGE0) // bench.PERIOD), []).append(t)
    return [max(v) - min(v) for _, v in sorted(per_edge.items())]


def main(out):
    out.mkdir(parents=True)
    pdk = find_pdk()
    texts = bench.netlist_schematics(out, pdk)
    split = {0: [0], 1: [1], 2: list(range(2, 62)), 62: [62],
             **{g: [g] for g in range(63, 67)}}
    merged = crossings(simulate(out / "merged", texts, pdk))
    assert set(bench.classes(WALK)) == {0, 1, 63, 64, 65, 66}, bench.classes(WALK)
    separate = crossings(simulate(out / "separate", texts, pdk, split))
    fine = crossings(simulate(out / "fine", texts, pdk, tmax="10p"))
    same = {f"{side}{g}": f"{side}1" for side in ("gp", "gm") for g in (2, 62)}
    result = {
        "walk": WALK, "point": "mos_ss/-40C/1.08V",
        "merge_max_crossing_difference_ps": compare(merged, separate, same) * 1e12,
        "timestep_max_crossing_difference_ps": compare(merged, fine, {}) * 1e12,
        "skew_ps_100p": [s * 1e12 for s in skews(merged)],
        "skew_ps_10p": [s * 1e12 for s in skews(fine)],
    }
    (out / "check.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
