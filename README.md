# sg13g2-current-dac

A segmented current-steering DAC on the [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It converts a 10-bit digital input word at up to 100 MS/s into a differential output current by steering a segmented array of matched unary and binary current sources (`6 unary + 4 binary`) into dual 50-ohm loads. It is the IHP SG13G2 port of [`gf180-current-dac`](https://github.com/2AMLogic/gf180-current-dac) and [`sky130-current-dac`](https://github.com/2AMLogic/sky130-current-dac).

## Status

```
Area (measured, post-layout): not yet measured
Design stage: schematic-sim
```

<!-- The two fields above are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

The [LSB current cell](design/README.md) has an xschem schematic and
[fixed-bias compliance and mismatch measurements](sim/unit-cell/README.md), the comparison
for the on-macro [reference receiver and bias network](design/README.md#reference-receiver-and-bias-network),
which has its own [characterization record](sim/bias-network/records/20261231-044259-97a77d6.md). The [registered 6+4 decoder](rtl/README.md)
has an exhaustive cocotb regression. The [SG13G2 smoke fixture](sim/README.md)
exercises the MOS and resistor models across process corners and in a seeded
local-mismatch run. The [supply probes](sim/README.md#dr-0001-supply-probes) record the LV/HV comparison before layout.
A [floorplan estimate](layout/README.md) puts the macro at 1.570 mm²; the macro
area row remains proposed. Integrated DAC simulation and layout are still to come.

**Design dependencies**

- The [supply and unit-cell decision](spec/decision-records/DR-0001-supply-and-unit-cell.md) selects a 1.2 V `sg13_lv` array. The supply and device family are ratified on [recorded pre-layout probes](sim/supply_probe/records/20261230-203242-27ad8dd.md). The [sized LSB cell](sim/unit-cell/README.md) supplies the unit-level evidence for the ratified impedance and source-spread rows ([DR-0002](spec/decision-records/DR-0002-unit-targets-and-macro-area.md)).
- The macro receives a reference current at its boundary. The system reference generator can use [sg13g2-bandgap](https://github.com/2AMLogic/sg13g2-bandgap) and [sg13g2-opamp](https://github.com/2AMLogic/sg13g2-opamp). Its accuracy and power boundary are defined in the target spec.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification (issue #1)

Section numbers in the test column refer to the [target specification](spec/target-spec.md).
The [supply decision](spec/decision-records/DR-0001-supply-and-unit-cell.md) derives the unit-cell targets.

| Parameter | Target | Stretch | Test | Status |
|---|---|---|---|---|
| Resolution & segmentation | 10 bits, 6 unary + 4 binary, two 50 Ω loads | 12 bits | §§1, 3 | RATIFIED |
| Update rate | 100 MS/s | 200 MS/s | §1 | RATIFIED |
| Analog / digital supplies | Common 1.20 V ±10%, `sg13_lv` array and decoder | — | §1, DR-0001 | RATIFIED |
| Full-scale current per output | 2.000 mA nominal, 1.8–2.2 mA loaded | — | §1 | RATIFIED |
| Static linearity | Peak absolute INL and DNL ≤0.5 LSB jointly in ≥99.7% of arrays | ≤0.25 LSB | §§2–3 | RATIFIED |
| SFDR near 0.45 × f_clk | ≥60 dBc | ≥70 dBc | §4 | RATIFIED |
| Unit-cell DC output impedance | ≥100 MΩ over the compliance window | ≥150 MΩ | §2, DR-0001, DR-0002 | RATIFIED |
| Source gate area & local mismatch | ≥800 µm² per unit, source current σ/mean ≤0.50% | — | §3, DR-0001, DR-0002 | RATIFIED |
| Active power at full scale, 100 MS/s | ≤8.0 mW | — | §5 | proposed |
| Macro area | ≤1.60 mm² | ≤1.40 mm² | §5 | proposed |

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read
centrally pinned instructions and record their reviews against the PR's current
head; once every review that applies approves that head, the PR merges without
prior operator sign-off (the operator holds a 24-hour post-merge veto, and
nothing posts `2am/ratification` here). The review instructions are not stored
in this repo, and a new push to the PR starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
flow/          synthesis + place-and-route (Yosys, OpenROAD)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
rtl/           Verilog sources
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
verification/  cocotb testbenches
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
