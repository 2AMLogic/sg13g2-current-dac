"""Dimensioned pre-layout floorplan of the DAC macro. An estimate, not a layout.

Geometry is in micrometres. The numbers come from the landed LSB cell
(design/lsb_cell.sch) and SG13G2 layout rules Rev. 0.4.

    python3 layout/floorplan.py                 # print the area accounting
    python3 layout/floorplan.py --write         # refresh floorplan.json and .svg
    python layout/floorplan.py --gds DIR        # needs the `klayout` package
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

# SG13G2 layout rules used below (um).
RULES = {
    "Act.b": 0.21, "Gat.b": 0.18, "Gat.c": 0.18,
    "Cnt.a": 0.16, "Cnt.b": 0.18, "Cnt.c": 0.07, "Cnt.d": 0.07,
    "Cnt.e": 0.14, "Cnt.f": 0.11, "M1.a": 0.16, "M1.b": 0.18, "M1.c1": 0.05,
    "pSD.a": 0.31, "pSD.d": 0.18, "LU.b": 20.0,
}
ACTIV_WINDOW = 800.0        # AFil.g2 / AFil.g3 window side
ACTIV_WINDOW_MAX = 0.65     # AFil.g3
ACTIV_GLOBAL_MAX = 0.55     # AFil.g1, a whole-chip rule
AREA_LIMIT_MM2 = 1.60
AREA_STRETCH_MM2 = 1.40

LAYERS = {"Activ": (1, 0), "GatPoly": (5, 0), "Cont": (6, 0),
          "Metal1": (8, 0), "pSD": (14, 0), "prBoundary": (189, 0)}

# Landed device sizes: (W, L, parallel multiplier).
MSRC = (10.0, 10.0, 9)
MCAS = (2.0, 1.0, 1)
MSW = (1.2, 0.25, 1)        # two of these

UNIT_PITCH = (33.0, 36.0)   # horizontal, vertical
GRID = 32                   # 32 x 32 sites
QUADRANT = GRID // 2
CHANNEL = 110.0             # unit edge to unit edge across the central cross
MATCHING = 5.0              # kept free of periphery beside every unit edge
RING = 20.0                 # outer unit edge to macro boundary

# Standard-cell area from `klt synthesize` of rtl/thermometer_decoder.v against
# sg13g2_stdcell typ_1p20V_25C (239 instances).
DECODER_CELL_AREA = 4636.0
STDCELL_ACTIV_FRACTION = 0.40   # assumed upper value inside a placed std-cell block
BIAS_UNITS = 20             # 16 reference-receiver units + 4 replica positions


def snap(v):
    return round(v * 200) / 200     # 5 nm manufacturing grid


def box(layer, x0, y0, x1, y1):
    return (layer, snap(x0), snap(y0), snap(x1), snap(y1))


def contact_column(x, y0, y1):
    """Contacts and an M1 strap in a diffusion column whose contact starts at x."""
    a, pitch, enc = RULES["Cnt.a"], RULES["Cnt.a"] + RULES["Cnt.b"], RULES["Cnt.c"]
    n = int((y1 - y0 - 2 * enc - a) / pitch) + 1
    shapes = [box("Cont", x, y0 + enc + i * pitch, x + a, y0 + enc + i * pitch + a)
              for i in range(n)]
    cap = RULES["M1.c1"]
    top = y0 + enc + (n - 1) * pitch + a
    shapes.append(box("Metal1", x - cap, y0 + enc - cap, x + a + cap, top + cap))
    return shapes


def transistor(x, y, w, length, fingers):
    """Multi-finger MOS with shared diffusion, lower-left Activ corner (x, y)."""
    a, enc, space = RULES["Cnt.a"], RULES["Cnt.c"], RULES["Cnt.f"]
    end, shared = enc + a + space, 2 * space + a
    total = fingers * length + 2 * end + (fingers - 1) * shared
    shapes = [box("Activ", x, y, x + total, y + w)]
    gate_top = y + w + RULES["Cnt.e"] + a + RULES["Cnt.d"]
    shapes += contact_column(x + enc, y, y + w)
    for i in range(fingers):
        gx = x + end + i * (length + shared)
        shapes.append(box("GatPoly", gx, y - RULES["Gat.c"], gx + length, gate_top))
        # One gate contact above the channel, on a landing pad for short gates.
        pad = a + 2 * RULES["Cnt.d"]
        if length < pad:
            shapes.append(box("GatPoly", gx + (length - pad) / 2, y + w + RULES["Cnt.e"] - RULES["Cnt.d"],
                              gx + (length + pad) / 2, gate_top))
        cx, cy = gx + length / 2 - a / 2, y + w + RULES["Cnt.e"]
        shapes.append(box("Cont", cx, cy, cx + a, cy + a))
        shapes.append(box("Metal1", cx - 0.07, cy - 0.07, cx + a + 0.07, cy + a + 0.07))
        shapes += contact_column(gx + length + space, y, y + w)
    return shapes


def unit_shapes():
    """Device-level footprint of one LSB cell: no inter-device routing."""
    width, height = UNIT_PITCH
    w, length, m = MSRC
    shapes = [box("prBoundary", 0, 0, width, height)]
    # Full-height substrate tie column, shared with the neighbour on the right.
    shapes.append(box("Activ", 0.30, 0, 0.60, height))
    shapes.append(box("pSD", 0.20, -0.1, 0.70, height + 0.1))
    shapes += contact_column(0.37, 0.1, height - 0.1)
    # Source: m = 9 as three rows of three fingers.
    row_pitch = w + 0.37 + RULES["Gat.b"] + RULES["Gat.c"]
    rows = m // 3
    for r in range(rows):
        shapes += transistor(1.0, 0.5 + r * row_pitch, w, length, 3)
    y = 0.5 + rows * row_pitch + 0.06
    shapes += transistor(1.0, y, MCAS[0], MCAS[1], 1)
    shapes += transistor(4.0, y, MSW[0], MSW[1], 2)
    return shapes


def area(shape):
    return (shape[3] - shape[1]) * (shape[4] - shape[2])


def unit_activ():
    return sum(area(s) for s in unit_shapes() if s[0] == "Activ")


def macro_size(channel=CHANNEL):
    return tuple(2 * QUADRANT * p + channel + 2 * RING for p in UNIT_PITCH)


def unit_origin(row, col, channel=CHANNEL):
    """Lower-left corner of site (row, col); the cross splits the grid in four."""
    return tuple(RING + i * p + (channel if i >= QUADRANT else 0)
                 for i, p in zip((col, row), UNIT_PITCH))


def periphery(channel=CHANNEL):
    """Named blocks as (name, x, y, width, height, Activ area)."""
    width, height = macro_size(channel)
    cx, cy = width / 2, height / 2
    usable = channel - 2 * MATCHING
    arm = BIAS_UNITS // 2 * UNIT_PITCH[0]
    inner = channel / 2 + 10
    stdcell = STDCELL_ACTIV_FRACTION
    blocks = [
        ("decoder", cx - usable / 2, 60.0, usable, 120.0, DECODER_CELL_AREA * stdcell),
        ("clock_buffers", cx - usable / 2, 190.0, usable, 40.0, 500 * stdcell),
        ("switch_drivers", cx - usable / 2, 240.0, usable, 100.0, 2500 * stdcell),
    ]
    for name, x in (("bias_reference_left", cx - inner - arm),
                    ("bias_reference_right", cx + inner)):
        blocks.append((name, x, cy - UNIT_PITCH[1] / 2, arm, UNIT_PITCH[1],
                       BIAS_UNITS // 2 * unit_activ()))
    return blocks


def rings(channel=CHANNEL):
    """Concentric outer rings as (name, inset from boundary, width, Activ fraction)."""
    return [("pin_landing", 0.0, 2.0, 0.0), ("vdd_ring", 2.0, 4.0, 0.0),
            ("vss_ring", 7.0, 8.0, 0.0), ("ptap_guard", 16.0, 1.0, 1.0),
            ("matching_space", RING - MATCHING + 2, MATCHING - 2, 0.0)]


def pins(channel=CHANNEL):
    """Pin landing positions on the boundary as (name, x, y)."""
    width, height = macro_size(channel)
    bottom = ["clk"] + [f"code[{i}]" for i in range(10)]
    out = [(n, width / 2 - 40 + 8 * i, 0.0) for i, n in enumerate(bottom)]
    out += [("P", width / 2 - 100, height), ("M", width / 2 + 100, height),
            ("iref", 0.0, height / 2), ("VDD", 0.0, height / 4), ("VSS", width, height / 4)]
    return out


def ring_strips(channel=CHANNEL):
    """(x0, y0, x1, y1, density) for the outer rings that contain Activ."""
    width, height = macro_size(channel)
    out = []
    for _, lo, w, density in rings(channel):
        if density:
            hx, hy = width - lo, height - lo
            out += [(lo, lo, hx, lo + w, density), (lo, hy - w, hx, hy, density),
                    (lo, lo + w, lo + w, hy - w, density),
                    (hx - w, lo + w, hx, hy - w, density)]
    return out


def activ_rects(channel=CHANNEL):
    """(x0, y0, x1, y1, density) covering all Activ in the macro."""
    activ = [s for s in unit_shapes() if s[0] == "Activ"]
    rects = []
    for row in range(GRID):
        for col in range(GRID):
            ox, oy = unit_origin(row, col, channel)
            rects += [(ox + x0, oy + y0, ox + x1, oy + y1, 1.0)
                      for _, x0, y0, x1, y1 in activ]
    for _, x, y, w, h, a in periphery(channel):
        rects.append((x, y, x + w, y + h, a / (w * h)))
    return rects + ring_strips(channel)


def axis_positions(length, step):
    last = length - ACTIV_WINDOW
    return [i * step for i in range(int(last // step) + 1)] + [last]


def max_window_density(rects, width, height, step=4.0):
    """Densest 800 um window lying inside the macro, on a `step` um lattice."""
    worst = (0.0, 0.0, 0.0)
    for x in axis_positions(width, step):
        columns = []
        for x0, y0, x1, y1, d in rects:
            ox = min(x1, x + ACTIV_WINDOW) - max(x0, x)
            if ox > 0:
                columns.append((y0, y1, ox * d))
        for y in axis_positions(height, step):
            total = 0.0
            for y0, y1, weight in columns:
                oy = min(y1, y + ACTIV_WINDOW) - max(y0, y)
                if oy > 0:
                    total += weight * oy
            density = total / ACTIV_WINDOW ** 2
            if density > worst[0]:
                worst = (density, x, y)
    return worst


def uniform_array_density():
    """Window density of an unbroken array at the same unit pitch."""
    return unit_activ() / (UNIT_PITCH[0] * UNIT_PITCH[1])


def neighbour_limit(rects, width, height):
    """Highest uniform Activ density outside the boundary that keeps AFil.g3.

    Checked for windows centred on the boundary's corners and edge midpoints
    and overlapping it by half.
    """
    half = ACTIV_WINDOW / 2
    limit = 1.0
    for cx in (0, width / 2, width):
        for cy in (0, height / 2, height):
            if cx == width / 2 and cy == height / 2:
                continue
            x, y = cx - half, cy - half
            inside = sum(
                max(0, min(x1, x + ACTIV_WINDOW) - max(x0, x)) *
                max(0, min(y1, y + ACTIV_WINDOW) - max(y0, y)) * d
                for x0, y0, x1, y1, d in rects)
            covered = ((min(width, x + ACTIV_WINDOW) - max(0, x)) *
                       (min(height, y + ACTIV_WINDOW) - max(0, y)))
            outside = ACTIV_WINDOW ** 2 - covered
            limit = min(limit, (ACTIV_WINDOW_MAX * ACTIV_WINDOW ** 2 - inside) / outside)
    return limit


def accounting(channel=CHANNEL):
    width, height = macro_size(channel)
    rects = activ_rects(channel)
    total_activ = sum((x1 - x0) * (y1 - y0) * d for x0, y0, x1, y1, d in rects)
    density, wx, wy = max_window_density(rects, width, height)
    macro = width * height / 1e6
    units = GRID * GRID * UNIT_PITCH[0] * UNIT_PITCH[1] / 1e6
    cross = (width - 2 * RING) * (height - 2 * RING) / 1e6 - units
    return {
        "status": "floorplan estimate; not a DRC-clean, LVS-matched macro",
        "unit_pitch_um": list(UNIT_PITCH),
        "unit_activ_um2": round(unit_activ(), 3),
        "source_gate_area_um2": MSRC[0] * MSRC[1] * MSRC[2],
        "sites": {"total": GRID * GRID, "active": GRID * GRID - 1, "dummy": 1,
                  "dummy_site": 528},
        "quadrant_um": [QUADRANT * p for p in UNIT_PITCH],
        "channel_um": channel,
        "matching_space_um": MATCHING,
        "outer_ring_um": RING,
        "macro_um": [width, height],
        "area_mm2": {"unit_sites": round(units, 4), "central_cross": round(cross, 4),
                     "outer_ring": round(macro - units - cross, 4),
                     "macro": round(macro, 4)},
        "limit_mm2": AREA_LIMIT_MM2,
        "limit_margin_pct": round(100 * (1 - macro / AREA_LIMIT_MM2), 2),
        "stretch_mm2": AREA_STRETCH_MM2,
        "meets_limit": macro <= AREA_LIMIT_MM2,
        "meets_stretch": macro <= AREA_STRETCH_MM2,
        "activ": {
            "total_mm2": round(total_activ / 1e6, 4),
            "macro_average": round(total_activ / (width * height), 4),
            "max_800um_window": round(density, 4),
            "max_window_origin_um": [wx, wy],
            "window_limit": ACTIV_WINDOW_MAX,
            "uniform_array": round(uniform_array_density(), 4),
            "neighbour_density_limit": round(neighbour_limit(rects, width, height), 3),
            "min_chip_area_for_global_limit_mm2":
                round(total_activ / ACTIV_GLOBAL_MAX / 1e6, 3),
        },
        "blocks_um": [{"name": n, "x": x, "y": y, "width": w, "height": h,
                       "activ_um2": round(a, 1)}
                      for n, x, y, w, h, a in periphery(channel)],
        "rings_um": [{"name": n, "inset": i, "width": w} for n, i, w, _ in rings(channel)],
        "pins_um": [{"name": n, "x": x, "y": y} for n, x, y in pins(channel)],
    }


def svg():
    width, height = macro_size()

    def rect(x, y, w, h, fill, title):
        return (f'<rect x="{x:g}" y="{height - y - h:g}" width="{w:g}" height="{h:g}" '
                f'fill="{fill}"><title>{title}</title></rect>')

    def text(x, y, s, size=22, anchor="middle"):
        return (f'<text x="{x:g}" y="{height - y:g}" font-size="{size}" '
                f'font-family="sans-serif" text-anchor="{anchor}">{s}</text>')

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-90 -70 {width + 180:g} '
           f'{height + 140:g}" width="800">',
           rect(-90, -70, width + 180, height + 140, "#fff", "page"),
           rect(0, 0, width, height, "#ddd", "macro boundary")]
    colours = {"pin_landing": "#999", "vdd_ring": "#e8a0a0", "vss_ring": "#9bb7e8",
               "ptap_guard": "#6a6", "matching_space": "#fff2b0"}
    for name, inset, w, _ in rings():
        for x, y, rw, rh in ((inset, inset, width - 2 * inset, w),
                             (inset, height - inset - w, width - 2 * inset, w),
                             (inset, inset, w, height - 2 * inset),
                             (width - inset - w, inset, w, height - 2 * inset)):
            out.append(rect(x, y, rw, rh, colours[name], name))
    for row in range(GRID):
        for col in range(GRID):
            x, y = unit_origin(row, col)
            site = GRID * row + col
            fill = {495: "#e67e22", 528: "#555"}.get(site, "#7fb3a8")
            out.append(rect(x + 0.6, y + 0.6, UNIT_PITCH[0] - 1.2, UNIT_PITCH[1] - 1.2,
                            fill, f"site {site}"))
    for name, x, y, w, h, _ in periphery():
        out.append(rect(x, y, w, h, "#b9a3e3", name))
        out.append(text(x + w / 2, y + h / 2 - 5, name.replace("_", " "), 12))
    for name, x, y in pins():
        out.append(rect(x - 3, min(max(y - 3, 0), height - 6), 6, 6, "#000", name))
    out.append(text(width / 2, height + 20,
                    f"{width:g} x {height:g} um = {width * height / 1e6:.4f} mm2 "
                    "(floorplan estimate)"))
    out.append(text(width / 2, -40,
                    f"unit {UNIT_PITCH[0]:g} x {UNIT_PITCH[1]:g} um; cross channel "
                    f"{CHANNEL:g} um; orange = LSB site 495, dark = dummy 528"))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def write_gds(directory):
    """Unit footprint, placed units, and two streams for the density deck."""
    import klayout.db as kdb

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    def build(name, placements, extra=()):
        layout = kdb.Layout()
        layout.dbu = 0.001
        unit = layout.create_cell("lsb_footprint")
        for layer, *coords in unit_shapes():
            if layer != "prBoundary":
                unit.shapes(layout.layer(*LAYERS[layer])).insert(kdb.DBox(*coords))
        top = unit
        if placements is not None:
            top = layout.create_cell(name)
            for x, y in placements:
                top.insert(kdb.DCellInstArray(unit.cell_index(), kdb.DTrans(kdb.DVector(x, y))))
            for layer, *coords in extra:
                top.shapes(layout.layer(*LAYERS[layer])).insert(kdb.DBox(*coords))
        options = kdb.SaveLayoutOptions()
        options.gds2_write_timestamps = False
        layout.write(str(directory / f"{name}.gds"), options)

    build("lsb_footprint", None)
    width, height = macro_size()
    boundary = [("prBoundary", 0, 0, width, height)]
    units = [unit_origin(r, c) for r in range(GRID) for c in range(GRID)]
    build("floorplan", units, boundary)
    # Density only: undrawn periphery Activ stands in as equal-area strips.
    # These are not devices, so run nothing but the density deck on this one.
    strips = [box("Activ", x, y, x + a / h, y + h) for _, x, y, w, h, a in periphery()]
    strips += [box("Activ", *r[:4]) for r in ring_strips()]
    build("floorplan_density", units, boundary + strips)
    build("uniform_array",
          [(c * UNIT_PITCH[0], r * UNIT_PITCH[1]) for r in range(GRID) for c in range(GRID)],
          [("prBoundary", 0, 0, GRID * UNIT_PITCH[0], GRID * UNIT_PITCH[1])])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="refresh committed artifacts")
    parser.add_argument("--gds", metavar="DIR", help="write GDS streams for DRC")
    args = parser.parse_args()
    if args.gds:
        write_gds(args.gds)
        return
    report = json.dumps(accounting(), indent=2) + "\n"
    if args.write:
        (HERE / "floorplan.json").write_text(report)
        (HERE / "floorplan.svg").write_text(svg())
    print(report, end="")


if __name__ == "__main__":
    main()
