# MOS process negative control

On 2026-12-30, ngspice 47 and IHP-Open-PDK v0.3.0
(`5cccb161f7492697cfa52eb14dc03beb00bdca9e`) ran the following command
from the repository root after [model installation](../README.md).

```sh
python3 -m sim.harness.cli selftest sim/smoke --jobs 4
```

Both grids returned all four branch currents at 45 distinct requested PVT
points. The Cartesian product uses five MOS corners, three temperatures
(−40, 27, 125 °C) and three fixture supplies (1.08, 1.20, 1.32 V).
The labels and biases are identical in the control. Every control deck
selects `mos_tt`. Both grids use `res_typ`.

| Requested MOS section | NMOS 1 at 27 °C, 1.20 V (µA) | Forced typical (µA) |
|---|---:|---:|
| mos_tt | 35.090141 | 35.090141 |
| mos_ff | 51.331564 | 35.090141 |
| mos_ss | 22.326043 | 35.090141 |
| mos_fs | 42.723364 | 35.090141 |
| mos_sf | 28.244024 | 35.090141 |

The harness compares the five process results at each fixed temperature
and supply, computes `100 × (max − min) / abs(mean)`, and reports the
largest spread across the nine slices.

```text
normal: 45 distinct PVT points with all 4 measurements
  imos1_a max process spread: 114.823%
  imos2_a max process spread: 114.823%
  ires1_a max process spread: 0%
  ires2_a max process spread: 0%
forced typical: 45 distinct PVT points with all 4 measurements
  imos1_a max process spread: 0%
  imos2_a max process spread: 0%
  ires1_a max process spread: 0%
  ires2_a max process spread: 0%
ok: corner switching demonstrably changes the simulated result
```
