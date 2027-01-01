"""Full combinational decoder: code-to-D delay ahead of the output flip-flops.

The skew bench holds only the logic feeding the flip-flops it simulates, so it
cannot show that all 63 unary data paths meet the 1 ns setup. This bench runs
every mapped combinational cell over all 368 section-1 changes and measures the
last 50 % crossing of each unary D net after each change. Binary D pins are the
code pins themselves.
"""
from sim.clock_skew import bench

STEP = 4e-9
D_LOAD = "2f"      # one flip-flop D pin (Liberty lists 1.4 fF at typical)


def codes():
    out = [0]
    for a, b in bench.REQUIRED:
        if out[-1] != a:
            out.append(a)
        out.append(b)
    return out


def change(j):
    return STEP * j


def d_nets():
    flops, logic = bench.cone([f"unary_{i}" for i in range(63)])
    return [flops[f"unary_{i}"]["D"] for i in range(63)], logic


def testbench(pdk):
    cells = bench.stdcell_subckts(pdk)
    nets, logic = d_nets()
    lines = []
    for i, (cell, pins) in enumerate(logic):
        order = cells[cell][0]
        pins = {k: v.replace("code_", "code") for k, v in pins.items()}
        lines.append(f"Xg{i} " + " ".join(
            pins.get(p, "0" if p == "VSS" else "vdd") for p in order) + f" {cell}")
    sequence = codes()
    stimulus = []
    for bit in range(10):
        changes = [(change(j), c >> bit & 1) for j, c in enumerate(sequence) if j]
        stimulus.append(bench.pwl(f"d{bit}_u", sequence[0] >> bit & 1, changes))
        stimulus.append(f"Bd{bit} code{bit} 0 V=v(d{bit}_u)*v(vdd)\n")
    return "\n".join([
        "* full mapped decoder logic (circuit body; klt sim adds corner cards)",
        *[cells[c][1] for c in sorted({c for c, _ in logic})],
        "Vdd vdd 0 DC 1.2", "".join(stimulus), *lines,
        *[f"Cd{i} {net} 0 {D_LOAD}" for i, net in enumerate(nets)], "",
    ])


def request(netlist_name, processes, temperatures, rails):
    result = bench.request(netlist_name, bench.walks()["skew"], processes, temperatures, rails)
    nets, _ = d_nets()
    result["analysis"]["args"] = f"10p {change(len(codes())) * 1e9:.1f}n 0 100p"
    result["measurements"] = [
        {"name": f"d{i}", "crossings": {"signal": f"v({net})",
                                        "level": {"frac_of": "vdd", "fraction": 0.5},
                                        "edge": "either", "max": 5000}}
        for i, net in enumerate(nets)]
    result["options"]["save_vectors"] = [f"v({net})" for net in sorted(set(nets))]
    return result


def grade(corner):
    """(largest code-to-D delay in s, problems) for one PVT point."""
    sequence = codes()
    found = {m["name"]: m.get("crossings") for m in corner.get("measurements", [])}
    worst, problems = 0.0, []
    for i in range(63):
        series = found.get(f"d{i}")
        if series is None or series.get("truncated"):
            problems.append(f"d{i}: unresolved")
            continue
        seen = {}
        for time in series["times"]:
            # A change at change(j) ramps from half a ramp early.
            j = int((time + bench.RAMP) // STEP)
            seen.setdefault(j, []).append(time - change(j))
        for j in range(1, len(sequence)):
            flips = bench.enables(sequence[j])[i] != bench.enables(sequence[j - 1])[i]
            times = seen.get(j, [])
            if len(times) % 2 != flips:
                problems.append(f"d{i} {sequence[j - 1]}->{sequence[j]}: wrong final level")
            if times:
                worst = max(worst, max(times))
    return worst, problems
