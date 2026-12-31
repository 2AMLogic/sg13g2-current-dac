# layout

Physical verification (DRC/LVS) and its tooling. Where the artifacts land is decided by the flow this repo adopts.

## Macro floorplan estimate

[`floorplan.py`](floorplan.py) is the dimensioned floorplan. It writes
[`floorplan.json`](floorplan.json) (every block, ring, pin and the area
accounting) and [`floorplan.svg`](floorplan.svg). It is an **estimate**: the
unit footprint has device geometry but no inter-device routing, the periphery
is reserved area, and nothing has been LVS-matched.

![Macro floorplan](floorplan.svg)

**Macro boundary 1206 × 1302 µm = 1.5702 mm².** This is 0.030 mm² (1.86%) under
the 1.60 mm² limit and 0.170 mm² over the 1.40 mm² stretch. The boundary
excludes the items listed in [target spec §5](../spec/target-spec.md#5-power-and-area-boundaries).

### Unit pitch: 33 µm horizontal × 36 µm vertical

The footprint is the [landed cell](../design/README.md): source m = 9 of
10 × 10 µm as three rows of three fingers, then the cascode and both switches
in one row, with one full-height substrate tie column per pitch. Rule values
are from SG13G2 layout rules Rev. 0.4 (IHP-Open-PDK 0.3.0).

| Direction | Build-up (µm) | Rules |
|---|---|---|
| Source row, horizontal | 3 × 10 gate + 2 × 0.34 end + 2 × 0.38 shared = 31.44 | Cnt.a 0.16, Cnt.c 0.07, Cnt.f 0.11 |
| Horizontal pitch | 0.20 + 0.50 tie implant + 0.30 to source Activ + 31.44 + 0.56 = 33.00 | pSD.a, pSD.c1, pSD.d |
| Source row, vertical | 10 + 0.37 gate contact + 0.18 poly space + 0.18 end cap = 10.73 | Cnt.e 0.14, Cnt.d 0.07, Gat.b, Gat.c 0.18 |
| Vertical pitch | 0.50 + 3 × 10.73 + 0.06 + 2.00 cascode + 1.25 routing and contact space = 36.00 | Gat.b, Act.b 0.21 |
| Latch-up | Every source Activ point is within 16.5 of a tie | LU.b ≤ 20 |

### Why the array is split by a cross channel

Source gates are Activ. SG13G2 limits Activ to **65% of any 800 × 800 µm
window** (AFil.g3). One footprint holds 959 µm² of Activ, 80.7% of its pitch
and 74.0% of a 36 × 36 µm pitch, so an unbroken 32 × 32 array fails that rule.
The floorplan splits it into four 16 × 16 quadrants of 528 × 576 µm with a
110 µm channel (5 µm matching space each side, 100 µm usable).

| Channel (µm) | Macro (mm²) | Densest window |
|---:|---:|---:|
| 40 | 1.3996 | 76.4% |
| 96 | 1.5353 | 66.3% |
| 104 | 1.5552 | 64.7% |
| **110** | **1.5702** | **63.7%** |

The split keeps mirrored sites (j, 1023 − j) point-symmetric, but the pitch is
no longer uniform across the channel. The
[array yield experiment](../spec/target-spec.md#3-static-yield-experiment) must
use these placed coordinates.

### Area accounting

| Part | Area (mm²) | Contents |
|---|---:|---|
| Unit sites | 1.2165 | 32 × 32: 1,023 active and dummy site 528 |
| Central cross | 0.2550 | Matching space, decoder, clock buffers, switch drivers, bias/reference receiver, routing, whitespace |
| Outer 20 µm ring | 0.0987 | Pin landing 2 µm, VDD ring 4, VSS ring 8, 1 µm substrate guard, matching space |
| **Macro** | **1.5702** | |

- **Decoder:** 100 × 120 µm for 4,636 µm² of standard cells (`klt synthesize`,
  `sg13g2_stdcell` typical, 239 instances).
- **Clock buffers and switch drivers:** 100 × 40 and 100 × 100 µm. These are
  allowances; neither circuit is designed.
- **Bias/reference receiver:** 20 unit footprints, 10 in each horizontal arm,
  for the 16-unit reference input and four replica positions. The bias circuit
  is not designed.
- **Power grid:** the outer rings plus straps on TopMetal1/TopMetal2 over the
  array. Straps add no area. IR drop is not analysed.
- **Routing:** group controls run from the drivers in the cross, and P, M and
  the bias lines run over the units. Nothing is routed.
- **Pins:** `clk` and `code[9:0]` on the bottom, `P` and `M` on the top, `iref`
  and `VDD` on the left and `VSS` on the right.

### What the estimate does not cover

- One ring of full dummy units around the array would add 132 sites, about
  0.157 mm². The floorplan has only the one dummy the spec requires.
- Nothing is reserved for MOS decoupling. The densest window has about
  8,000 µm² of Activ headroom.
- The integrating chip must hold neighbouring Activ density to about 61%
  (edge windows) and dilute the macro's 64% average to meet the 55% whole-chip
  rule AFil.g1.

### Reproduce

```sh
python3 layout/floorplan.py --write
python3 -m unittest sim.tests.test_floorplan
gds="$(mktemp -d)"
uvx --from klayout==0.30.12 python layout/floorplan.py --gds "$gds"
klt drc "$gds/floorplan.gds" --deck sg13g2
drc="$PDK_ROOT/ihp-sg13g2/libs.tech/klayout/tech/drc/run_drc.py"
run() { uv run --no-project --with klayout==0.30.12 --with docopt python -I "$drc" "$@"; }
run --path="$gds/floorplan.gds" --run_dir="$gds/main" --no_density
run --path="$gds/floorplan_density.gds" --run_dir="$gds/density" --density_only
run --path="$gds/uniform_array.gds" --run_dir="$gds/control" --density_only
```

The last two commands exit nonzero. See the
[recorded results](records/20261231-001803-0490920.md) for the expected
violations.
