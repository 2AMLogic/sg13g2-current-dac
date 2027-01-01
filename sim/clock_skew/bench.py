"""Compose the transistor-level clock-to-gate bench: netlist, stimulus, measurements."""
import re
import subprocess
from itertools import permutations
from pathlib import Path

from sim.harness.pdk import find_pdk

ROOT = Path(__file__).resolve().parents[2]
DECODER = ROOT / "sim/static_power/records/20261231-055419-886bc65/decoder_mapped.v"
SCHEMATICS = ("clk_buffer", "switch_driver", "lsb_cell", "bias_network")

PERIOD = 10e-9
EDGE0 = 5e-9          # 50 % point of the first rising macro clock edge
RAMP = 100e-12
SETUP = 1e-9
HOLD = 0.3e-9
WEIGHTS = [16] * 63 + [1, 2, 4, 8]     # unit loads of gate groups 0..66
GROUPS = range(len(WEIGHTS))
FLOP = "sg13g2_dfrbpq_1"

# The 368 minimum vectors of target-spec.md section 1.
CARRIES = [(16 * u - 1, 16 * u) for u in range(1, 64)]
ALIGNED = CARRIES + [(b, a) for a, b in CARRIES] + [(0, 1023), (1023, 0)]
LOW_BITS = [(496 + a, 496 + b) for a, b in permutations(range(16), 2)]
REQUIRED = ALIGNED + LOW_BITS


def enables(code):
    """Expected enable of each gate group (decoder order, then binary bits)."""
    return [int(code >> 4 > i) for i in range(63)] + [code >> i & 1 for i in range(4)]


def euler(start, edges):
    """Walk that uses every directed edge once (Hierholzer)."""
    todo = {}
    for a, b in edges:
        todo.setdefault(a, []).append(b)
    stack, walk = [start], []
    while stack:
        if todo.get(stack[-1]):
            stack.append(todo[stack[-1]].pop())
        else:
            walk.append(stack.pop())
    return walk[::-1]


def walks():
    """Directly exercise all required vectors in four clocked walks."""
    # Full-scale changes at the start of each walk establish both gate levels
    # for every group. The low-bit Euler tour uses each directed edge once.
    start = [0, 1023, 0]
    carries = {}
    for i, pairs in enumerate((CARRIES[:31], CARRIES[31:]), start=1):
        walk = start.copy()
        for a, b in pairs:
            walk.extend((a, b, a))
        carries[f"carries_{i}"] = walk
    low = euler(496, LOW_BITS)
    return carries | {"low_1": start + low[:121], "low_2": start + low[120:]}


def gate_names():
    return [f"{side}{g}" for g in GROUPS for side in ("gp", "gm")]


def netlist_schematics(work, pdk=None):
    pdk = pdk or find_pdk()
    texts = {}
    for name in SCHEMATICS:
        out = work / f"{name}.spice"
        subprocess.run(
            ["klt", "netlist", str(ROOT / f"design/{name}.sch"), "--block",
             "--rcfile", str(pdk.path / "libs.tech/xschem/xschemrc"),
             "--no-provenance-header", "--relative-paths", "--pdk", pdk.variant,
             "--pdk-root", str(pdk.path.parent), "-o", str(out)],
            check=True, stdout=subprocess.DEVNULL)
        texts[name] = out.read_text()
    return texts


def net(name):
    return re.sub(r"\[(\d+)\]", r"_\1", name.strip())


def stdcell_subckts(pdk):
    text = (pdk.path / "libs.ref/sg13g2_stdcell/spice/sg13g2_stdcell.spice").read_text()
    blocks = re.findall(r"^\.subckt (\S+) ([^\n]*)\n(.*?^\.ends[^\n]*\n)", text, re.M | re.S)
    return {name: (ports.split(), f".subckt {name} {ports}\n{body}") for name, ports, body in blocks}


def mapped_cells():
    """(cell type, {pin: net}) of the mapped decoder netlist."""
    text = DECODER.read_text()
    if re.search(r"^\s*assign\b", text, re.M):
        raise ValueError("mapped netlist has assigns; not handled")
    found = re.findall(r"^\s*(sg13g2_\w+)\s+\S+\s*\((.*?)\);", text, re.M | re.S)
    return [(cell, {p: net(v) for p, v in re.findall(r"\.(\w+)\(([^()]*)\)", body)})
            for cell, body in found]


def decoder_data_nets(cells):
    flops = {pins["Q"]: pins["D"] for cell, pins in cells if cell == FLOP}
    return [macro_net(flops[q_net(g)]) for g in GROUPS]


def macro_net(name):
    if name == "clk":
        return "ck"
    return name.replace("code_", "code") if name.startswith("code_") else name


def q_net(group):
    return f"unary_{group}" if group < 63 else f"binary_{group - 63}"


def pwl(name, initial, changes):
    """Unit-amplitude PWL; ``changes`` are (50 % time, new level) pairs."""
    points, level = [(0.0, initial)], initial
    for time, new in changes:
        if new != level:
            points += [(time - RAMP / 2, level), (time + RAMP / 2, new)]
            level = new
    text = [f"{t * 1e9:.4f}n {v}" for t, v in points]
    rows = "\n".join("+ " + " ".join(text[i:i + 6]) for i in range(0, len(text), 6))
    return f"V{name} {name} 0 PWL(\n{rows})\n"


def edge(k):
    return EDGE0 + k * PERIOD


def stimulus(walk):
    """Edge k samples code[k]; each launch at the gates uses the decoder's
    previous capture, so ``walk[0]`` is applied twice to initialise.

    A code is valid from SETUP before its edge to HOLD after it. In between, the
    pins leave that value at HOLD and carry the next code's complement
    before its SETUP boundary.
    """
    codes = [walk[0]] + walk
    out = [pwl("clk_u", 0, [c for k in range(len(codes) + 2)
                            for c in ((edge(k), 1), (edge(k) + PERIOD / 2, 0))])]
    for bit in range(10):
        changes = []
        for k, code in enumerate(codes):
            value = code >> bit & 1
            if k:
                # If the bit changes between codes, the post-hold level
                # already equals the next bit. Re-arm it halfway through the
                # cycle so the next setup edge is still present.
                changes.append((edge(k) - PERIOD / 2, 1 - value))
            changes.extend(((edge(k) - SETUP, value), (edge(k) + HOLD, 1 - value)))
        out.append(pwl(f"d{bit}_u", codes[0] >> bit & 1, changes))
    out.append("Bclk clk 0 V=v(clk_u)*v(vdd)\n")
    out += [f"Bd{bit} code{bit} 0 V=v(d{bit}_u)*v(vdd)\n" for bit in range(10)]
    return "".join(out)


def tstop(walk):
    # One edge of initialisation, one capture per code, one retiming edge.
    return edge(len(walk) + 2)


def testbench(walk, texts, pdk):
    """Use every mapped cell and connect each flip-flop D directly."""
    library = stdcell_subckts(pdk)
    cells = mapped_cells()
    subckts = [library[cell][1] for cell in sorted({cell for cell, _ in cells})]
    lines = []
    for i, (cell, pins) in enumerate(cells):
        supply = {"VSS": "0", "VDD": "vdd"}
        ports = [macro_net(pins[p]) if p in pins else supply[p] for p in library[cell][0]]
        lines.append(f"Xdec{i} {' '.join(ports)} {cell}")

    # Units within a group share every terminal. The device multiplier
    # preserves each group's parallel sink current and terminal charges.
    lsb = [ln for ln in texts["lsb_cell"].splitlines() if ln.startswith("XM")]
    sinks = {}
    for weight in sorted(set(WEIGHTS)):
        devices = [re.sub(r"\bm=(\d+)\b", lambda m: f"m={int(m[1]) * weight}", ln) for ln in lsb]
        sinks[weight] = "\n".join([f".subckt cells{weight} P M GP GM VBIAS VCAS VSS",
                                  *devices, ".ends", ""])
    for g, weight in enumerate(WEIGHTS):
        lines.append(f"Xdrv{g} {q_net(g)} ck gp{g} gm{g} vdd 0 switch_driver")
        lines.append(f"Xc{g} p m gp{g} gm{g} vbias iref 0 cells{weight}")
    return "\n".join([
        "* clock-to-gate bench (circuit body; klt sim adds corner cards)",
        texts["clk_buffer"], texts["switch_driver"], texts["bias_network"],
        *subckts, *sinks.values(),
        "Vdd vdd 0 DC 1.2",
        stimulus(walk),
        "Xbuf clk ck vdd 0 clk_buffer",
        *lines,
        "Iref vdd iref DC 31.2805u",
        "Xbias iref vbias vdd 0 bias_network",
        "Rp vdd p 50", "Cp p 0 1p", "Rm vdd m 50", "Cm m 0 1p",
        "",
    ])


def measurements():
    data = {f"d{g}": net for g, net in enumerate(decoder_data_nets(mapped_cells()))}
    gates = gate_names()
    signals = {g: g for g in gates} | data | {"ck": "ck"}
    samples = [
        {"name": name,
         "crossings": {"signal": f"v({node})", "level": {"frac_of": "vdd", "fraction": 0.5},
                       "edge": "rise" if name == "ck" else "either", "max": 3000}}
        for name, node in signals.items()
    ]
    # On the native time grid the comparison is either 0 or 1. Its 0.5
    # crossing is the midpoint of the sample interval bracketing the edge.
    for gate in gates:
        samples.append({"name": f"bracket_{gate}", "step_resolution": {
            "signal": f"(v({gate}) ge (v(vdd) / 2))", "level": 0.5,
            "edge": "either", "window": "1f", "max": 3000}})
    return samples


def request(netlist_name, walk, processes, temperatures, rails, tmax="100p"):
    pdk = find_pdk()
    items = measurements()
    return {
        "netlist": netlist_name,
        "engine": "ngspice",
        "models": {"pdk": pdk.variant, "lib": "libs.tech/ngspice/models/cornerMOSlv.lib"},
        "corners": {"process": processes, "temperature_c": temperatures,
                    "supply_v": {"vdd": rails}},
        "analysis": {"kind": "tran", "args": f"10p {tstop(walk) * 1e9:.1f}n 0 {tmax}"},
        "measurements": items,
        "options": {
            "timeout_s": 3600,
            "save_vectors": sorted({m["crossings"]["signal"] for m in items
                                    if "crossings" in m} | {"v(vdd)"}),
            "osdi_preload": [{"pdk_relative": f"libs.tech/ngspice/osdi/{n}.osdi"}
                             for n in ("psp103", "psp103_nqs")],
        },
    }
