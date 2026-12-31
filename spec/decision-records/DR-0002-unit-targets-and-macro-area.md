# DR-0002 · Unit-cell targets and the macro-area bound

Status: RATIFIED in part. The unit-cell output impedance row and the source
gate area and local mismatch row are ratified, with their bounds unchanged.
The macro area row stays proposed. No bound changes.

| Row | Bound | Evidence | Disposition |
|---|---|---|---|
| Unit-cell DC output impedance | ≥100 MΩ | 305.8 MΩ minimum | RATIFIED |
| Source gate area & local mismatch | ≥800 µm², σ/mean ≤0.50% | 900 µm², 0.464% worst | RATIFIED |
| Macro area | ≤1.60 mm² | 1.570 mm² floorplan estimate | proposed |

The unit-cell evidence is schematic-level, with ideal replica biases. It does
not qualify routed resistance, the bias network or array yield.

## Unit-cell DC output impedance

[Record 20261230-213129-ad6a2af](../../sim/unit-cell/records/20261230-213129-ad6a2af.md)
measures the source, cascode and steering switches of the
[landed cell](../../design/lsb_cell.sch).

- **Coverage:** 45 PVT points × nominal and ±2% reference × both selections,
  270 sweeps. Each steps both pins over rail to rail − 150 mV in 5 mV steps,
  259,470 points in all.
- **Minimum:** **305.8479 MΩ** at ss, 125 °C, 1.08 V, 31.90611 µA reference,
  M selected at **0.930 V** with P at **1.080 V**.
- **Failures:** no zero, negative or unresolved resistance.
- **Margin:** 3.06 times the limit. The 150 MΩ stretch is also met at this level.

## Source gate area and local mismatch

The [same record](../../sim/unit-cell/records/20261230-213129-ad6a2af.md) links
the [condition statistics](../../sim/unit-cell/corners/20261230-213129-ad6a2af/mismatch.csv)
and [raw draws](../../sim/unit-cell/corners/20261230-213129-ad6a2af/draws.csv.gz).

- **Geometry:** MSRC is 10 × 10 µm, m = 9: **900 µm²** of drawn
  current-setting gate per LSB. Cascode and switch gates are not counted.
- **Coverage:** for each experiment, 540 conditions (135 PVT/reference points ×
  two selections × 0 and 150 mV drop), 1,000 local draws each, at fixed replica
  biases. Seeds 20261230–20261364, one per PVT/reference point, are recorded per
  condition. The four states of a point share draws.
- **Source only:** worst σ/mean **0.46395%** at fs, −40 °C, 1.08 V,
  31.28050 µA, P, 150 mV drop, seed 20261339.
- **Complete cell:** worst σ/mean **0.47795%** at tt, −40 °C, 1.08 V,
  31.28050 µA, P, 0 mV drop, seed 20261231. This is an input to array
  qualification and is below the 0.55% site allocation of the §3 planning
  budget. It does not show that the static linearity row is met.
- **Sampling:** at 1,000 draws the standard error of a σ estimate is about
  2.2%, or 0.010 percentage points here.

## Macro area

The [floorplan](../../layout/README.md) is **1206 × 1302 µm = 1.5702 mm²**, an
estimate. It is under the 1.60 mm² limit by 1.86% and does not meet the
1.40 mm² stretch. [DRC probes](../../layout/records/20261231-001803-0490920.md)
pass on its device footprints and on the window density rules.

**Finding.** §5 planned a 36 µm pitch and an unbroken array. SG13G2 AFil.g3
caps Activ at 65% of any 800 µm window, and such an array is about 74% Activ.
At the 33 × 36 µm pitch used here the PDK deck rejects it at 80%. Array area is
therefore set largely by Activ density, not by device spacing.

**Why the row stays proposed.** The margin, 0.030 mm², is smaller than the
effect of choices not yet made.

| Open item | Exposure |
|---|---|
| Edge dummies: one ring of full units | about +0.157 mm², which exceeds the limit |
| Bias/reference network, drivers, clock tree | not designed; areas are allowances |
| Supply decoupling | none reserved |
| Signal, bias and power routing; metal density and slotting | not drawn or checked |
| Channel width | 96 µm fails AFil.g3; the estimate has 6 µm over the 104 µm case |

Ratification needs a floorplan or layout with the bias network and edge
structures decided, and enough margin to absorb routing. Options that may
recover area, none evaluated: eight source devices (800 µm², which the source
spread would have to be re-measured at), or interleaving more low-density
periphery within the array.

**Integration.** AFil.g1 limits whole-chip Activ to 55%. The macro averages
about 64%, so it constrains the chip that integrates it whatever the row says.
