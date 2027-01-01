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
# Carries simulated directly: the first, middle and last unary group.
DIRECT_CARRIES = (1, 32, 63)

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
    """Code walk per request; consecutive codes are launch transitions.

    One walk holds 0 <-> 1023, three carries in both directions and an Euler
    circuit over the 240 ordered low-nibble changes, joined by connector
    changes. A single request needs few batch jobs.
    """
    walk = [0, 1023, 0]
    for u in DIRECT_CARRIES:
        walk += [16 * u - 1, 16 * u, 16 * u - 1]
    return {"skew": walk + euler(496, LOW_BITS)}


def classes(walk):
    """Gate groups with identical enable sequences over ``walk``.

    Returns {representative group: members}. Pre-layout the members are the same
    flip-flop, driver and sink with the same inputs, so they share every node
    voltage and are simulated as one instance with a multiplier.
    """
    found = {}
    for g, sequence in enumerate(zip(*map(enables, walk))):
        found.setdefault((g >= 63 and g, sequence), []).append(g)
    return {members[0]: members for members in found.values()}


def gate_names(walk, groups=None):
    return [f"{side}{g}" for g in groups or classes(walk) for side in ("gp", "gm")]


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


def output_pin(cell):
    return {"sg13g2_dfrbpq_1": "Q", "sg13g2_tiehi": "L_HI"}.get(cell)


def cone(outputs):
    """The flip-flops driving ``outputs`` and every mapped cell in their fan-in."""
    cells = mapped_cells()
    driver = {}
    for cell, pins in cells:
        out = output_pin(cell) or ("Y" if "Y" in pins else "X")
        driver[pins[out]] = (cell, pins, out)
    flops = {q: driver[q][1] for q in outputs}
    todo = [p for pins in flops.values() for k, p in pins.items() if k not in ("Q", "CLK")]
    logic = {}
    while todo:
        name = todo.pop()
        if name in logic or name not in driver:
            continue
        cell, pins, out = driver[name]
        logic[name] = (cell, pins)
        todo += [p for k, p in pins.items() if k != out]
    return flops, [logic[k] for k in sorted(logic)]


def scaled(text, name, factor):
    """Copy of subcircuit ``name`` renamed ``name_m<factor>`` with m multiplied."""
    body = re.sub(r"\bm=(\d+)\b", lambda m: f"m={int(m[1]) * factor}", text)
    return re.sub(rf"(?im)^(\.subckt\s+){name}\b", rf"\g<1>{name}_m{factor}", body)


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
    pins carry its complement, so a hold or setup violation gives wrong gates.
    """
    codes = [walk[0]] + walk
    out = [pwl("clk_u", 0, [c for k in range(len(codes) + 2)
                            for c in ((edge(k), 1), (edge(k) + PERIOD / 2, 0))])]
    for bit in range(10):
        changes = []
        for k, code in enumerate(codes):
            value = code >> bit & 1
            changes += [(edge(k) - SETUP, value), (edge(k) + HOLD, 1 - value)]
        out.append(pwl(f"d{bit}_u", codes[0] >> bit & 1, changes))
    out.append("Bclk clk 0 V=v(clk_u)*v(vdd)\n")
    out += [f"Bd{bit} code{bit} 0 V=v(d{bit}_u)*v(vdd)\n" for bit in range(10)]
    return "".join(out)


def tstop(walk):
    # One edge of initialisation, one capture per code, one retiming edge.
    return edge(len(walk) + 2)


def testbench(walk, texts, pdk, groups=None):
    """Circuit body of one walk. ``groups`` overrides the merging (check only)."""
    cells = stdcell_subckts(pdk)
    merged = groups or classes(walk)
    flops, logic = cone([q_net(g) for g in merged])
    used = {cell for cell, _ in logic} | {"sg13g2_dfrbpq_1"}

    def instance(label, cell, pins):
        order = cells[cell][0]
        return f"X{label} " + " ".join(pins.get(p, "0" if p == "VSS" else "vdd") for p in order)

    code = {f"code_{i}": f"code{i}" for i in range(10)}
    lines = [instance(f"g{i}", cell, {k: code.get(v, v) for k, v in pins.items()}) + f" {cell}"
             for i, (cell, pins) in enumerate(logic)]
    subckts = [cells[c][1] for c in sorted(used)]
    lsb = [ln for ln in texts["lsb_cell"].splitlines() if ln.startswith("XM")]
    sinks = {}
    for g, members in merged.items():
        count, weight = len(members), WEIGHTS[g]
        pins = {k: code.get(v, v) for k, v in flops[q_net(g)].items()}
        data = pins["D"]
        # An ideal copy of D keeps the multiplied flip-flop off the logic net.
        lines.append(f"Ed{g} dd{g} 0 {data} 0 1")
        pins.update(CLK="ck", D=f"dd{g}")
        suffix = "" if count == 1 else f"_m{count}"
        lines.append(instance(f"ff{g}", "sg13g2_dfrbpq_1", pins) + f" sg13g2_dfrbpq_1{suffix}")
        lines.append(f"Xdrv{g} {q_net(g)} ck gp{g} gm{g} vdd 0 switch_driver{suffix}")
        units = weight * count
        sinks[units] = "\n".join(
            [f".subckt cells{units} P M GP GM VBIAS VCAS VSS",
             *[re.sub(r"\bm=(\d+)\b", lambda m: f"m={int(m[1]) * units}", ln) for ln in lsb],
             ".ends"]) + "\n"
        lines.append(f"Xc{g} p m gp{g} gm{g} vbias iref 0 cells{units}")
    for count in sorted({len(m) for m in merged.values()} - {1}):
        subckts += [scaled(cells["sg13g2_dfrbpq_1"][1], "sg13g2_dfrbpq_1", count),
                    scaled(texts["switch_driver"], "switch_driver", count)]
    return "\n".join([
        "* clock-to-gate bench (circuit body; klt sim adds corner cards)",
        texts["clk_buffer"], texts["switch_driver"], texts["bias_network"],
        *subckts, *[sinks[u] for u in sorted(sinks)],
        "Vdd vdd 0 DC 1.2",
        stimulus(walk),
        "Xbuf clk ck vdd 0 clk_buffer",
        *lines,
        "Iref vdd iref DC 31.2805u",
        "Xbias iref vbias vdd 0 bias_network",
        "Rp vdd p 50", "Cp p 0 1p", "Rm vdd m 50", "Cm m 0 1p",
        "",
    ])


def measurements(walk, groups=None):
    return [
        {"name": f"{gate}_{direction}",
         "crossings": {"signal": f"v({gate})", "level": {"frac_of": "vdd", "fraction": 0.5},
                       "edge": direction, "max": 1000}}
        for gate in gate_names(walk, groups) for direction in ("rise", "fall")
    ]


def request(netlist_name, walk, processes, temperatures, rails, tmax="100p", groups=None):
    pdk = find_pdk()
    return {
        "netlist": netlist_name,
        "engine": "ngspice",
        "models": {"pdk": pdk.variant, "lib": "libs.tech/ngspice/models/cornerMOSlv.lib"},
        "corners": {"process": processes, "temperature_c": temperatures,
                    "supply_v": {"vdd": rails}},
        "analysis": {"kind": "tran", "args": f"10p {tstop(walk) * 1e9:.1f}n 0 {tmax}"},
        "measurements": measurements(walk, groups),
        "options": {
            "timeout_s": 3000,
            "save_vectors": [f"v({g})" for g in gate_names(walk, groups)],
            "osdi_preload": [{"pdk_relative": f"libs.tech/ngspice/osdi/{n}.osdi"}
                             for n in ("psp103", "psp103_nqs")],
        },
    }
