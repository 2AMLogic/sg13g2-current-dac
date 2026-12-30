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
Design stage: spec
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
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

The specification is in draft. The [registered 6+4 decoder](rtl/README.md)
has an exhaustive cocotb regression. The [SG13G2 smoke fixture](sim/README.md)
exercises the MOS and resistor models across process corners and in a seeded
local-mismatch run. Current-cell design and layout follow specification review.

**Not being built yet, and what it waits on:**

- **Current-cell device family and analog supply.** `gf180-current-dac` uses 3.3 V devices while `sky130-current-dac` chose 1.8 V core devices. On SG13G2, `sg13_lv` runs at 1.2 V (tight cascode headroom) while `sg13_hv` runs at 3.3 V (larger minimum channel length and pitch). Issue #1 compares both options against output-impedance and Pelgrom mismatch requirements.
- **Bias reference and opamp.** Bias generation reuses [`sg13g2-bandgap`](https://github.com/2AMLogic/sg13g2-bandgap) and [`sg13g2-opamp`](https://github.com/2AMLogic/sg13g2-opamp).
- **Common-centroid array layout.** Waits for unit-cell Monte Carlo spread and output-impedance qualification.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification (DRAFT — engineering to ratify, see issue #1)

| Parameter | Target | Stretch |
|---|---|---|
| Resolution & segmentation | 10 bits (`6 bits unary + 4 bits binary`), differential current outputs into 50 Ω | 12 bits |
| Update rate (`f_clk`) | 100 MS/s across PVT | 200 MS/s |
| Analog / digital supplies | OPEN. Digital decoder 1.2 V ± 10 % (`sg13_lv`); analog array 1.2 V `sg13_lv` vs 3.3 V `sg13_hv` to be decided in issue #1 | — |
| Full-scale output current (`I_FS`) | 2.000 mA nominal (`1.8–2.2 mA`) per differential output into 50 Ω | — |
| Static linearity (`INL` / `DNL`) | ≤ 0.5 LSB in ≥ 99.7 % of mismatch Monte Carlo draws under endpoint fit and fixed-angle gradient model | ≤ 0.25 LSB |
| Dynamic linearity (`SFDR` near `0.45 × f_clk`) | ≥ 60 dBc across PVT | ≥ 70 dBc |
| Unit-cell DC output impedance (`Z_u`) | ≥ 26.2 MΩ at worst corner (required so finite-impedance INL stays well below 0.5 LSB across 1023 LSB cells into 50 Ω) | ≥ 40.4 MΩ |
| Unit-cell gate area & 1σ mismatch | OPEN. Derive from IHP SG13G2 Pelgrom mismatch models so unit current 1σ ≤ 0.50 % at worst corner | — |
| Active power at full scale, 100 MS/s | OPEN. Sibling budgets ≤ 15 mW (1.8 V sky130) / ≤ 30 mW (3.3 V gf180) | — |
| Macro area | OPEN. Sibling proposed bound ≤ 0.35 mm² | ≤ 0.22 mm² |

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
