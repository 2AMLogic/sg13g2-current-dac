# DR-0001 · Supply and unit cell

Status: RATIFIED in part. The common 1.20 V ±10% supply and the `sg13_lv`
device family are ratified. The unit-cell dimensions, area budget and
impedance figures below remain proposed.

The comparison below is recorded in
[probe record 20261230-203242-27ad8dd](../../sim/supply_probe/records/20261230-203242-27ad8dd.md):
4,185 DC points and 90 transient cases per family, none failed or missing,
with the toolchain pinned in [`sim/README.md`](../../sim/README.md).

**Disposition.** Adopt the LV choice. Every conducting LV stack device keeps
positive saturation margin across the probe grid, and no LV terminal pair in
either fixture exceeds its process or model-card figure. The HV candidate
exceeds model-card thresholds in both fixtures. These are pre-layout probes
with ideal bias and lumped loads; they do not qualify the implemented DAC.

Use a common 1.20 V ±10% rail for the `sg13_lv` NMOS sink array, steering
drivers and decoder. Budget 800 µm² of drawn **source** gate per 1-LSB unit.
The thin-oxide stack has just 21 mV of simulated saturation margin at its
limiting point. Its loaded-cell DC impedance clears the allocation, and its
switches accept decoder-level signals directly. The 3.3 V alternative buys
headroom at the expense of source area, a regulated driver rail and a level
shifter that misses both the skew allocation and a model stress limit.

## Comparison at the DAC load

These are pre-layout sizing probes with ideal bias and lumped gate loads.
Both alternatives sink 2.000 mA/1023 = 1.95503 µA per unit nominal, with the
same 50 Ω per output. Sweep 1.8, 2.0 and 2.2 mA divided by 1023, all five
MOS corners and −40, 27, 125 °C. Sweep the selected output from VDD−150 mV
through VDD in 5 mV steps, with the deselected pin at VDD. That covers the
110 mV maximum loaded swing. The 135 current/PVT combinations per family
give 4,185 DC points each. Each entry below is its own worst case.

| Quantity | 1.2 V LV | 3.3 V HV candidate |
|---|---:|---:|
| Array rails in sweep | 1.08 / 1.20 / 1.32 V | 2.97 / 3.135 / 3.30 V |
| On-gate drive | Array rail | Separate 2.70 V rail |
| Source W/L, parallel multiplier (µm/µm) | 10/10, m=8 | 10/10, m=18 |
| Cascode W/L and each switch W/L (µm/µm) | 2/1 and 1.2/0.25 | 2/1 and 1.2/0.60 |
| Minimum V_DS − PSP vdss for source / cascode / on-switch | 55 / 249 / **21 mV** | **206** / 1,071 / 889 mV |
| Limiting compliance point (corner, °C, rail, full scale) | ff, 125, 1.08 V, 1.8 mA | ss, 125, 2.97 V, 2.2 mA |
| Two-transistor cascode resistance estimate, minimum | 21.6 MΩ | 1.37 GΩ |
| Complete selected-unit resistance, minimum dV/dI | **293 MΩ** (ss, 125 °C, 1.08 V) | **8.33 GΩ** (ss, −40 °C, 3.30 V) |
| Largest source g_m/I_D | 33.36 V⁻¹ (ff, −40 °C) | 25.23 V⁻¹ (ff, −40 °C) |
| Pelgrom area estimate / selected probe area | 684 / **800 µm²** | 1,258 / **1,800 µm²** |
| Worst complementary crossing skew / 10 ns period | 21.2 ps / 0.21% | 698 ps / 6.98% |
| Slowest driver propagation to 50% | 158 ps | 3.88 ns |

**Headroom and impedance.** At the low rails, 0.93 V and 2.82 V respectively
remain across the stack at the bottom of the compliance window. Grade the
smallest *individual* margin. A positive total could conceal an unsaturated
switch. For the source and cascode alone estimate
r_o1 + r_o2 + g_m2 r_o1 r_o2 with r_oi = 1/g_dsi, omitting body gain.
The on-switch is a further common-gate stage. Measure the complete unit at
its output with both gates biased and the steering state held. As a cross-check,
the smallest 5 mV sweep secants were 294 MΩ LV and 8.48 GΩ HV. The 100 MΩ
spec applies there. Routing drops, bias error, parasitics and local mismatch
still need circuit and extracted verification.

**Source area.** For drawn gate area A = mWL in µm² the IHP local model draws
independent threshold and mobility errors with σ(V_T) = A_VT/√A and
σ(µ)/µ = A_µ/√A. For LV/HV NMOS the coefficients are 3.9/7.0 mV·µm and
0.005/0.005 µm, respectively. These are single-instance σ coefficients.
The wrappers also draw W and L perturbations (LV 4 and 2 nm, HV 3 and 3 nm).
Using unit logarithmic sensitivities to mobility and W/L as a first estimate,

```text
σ²(I)/I² ≈ [(g_m/I_D × A_VT)² + A_µ²] / A + (σ_W/W)² + (σ_L/L)²
A_min    = [(g_m/I_D × A_VT)² + A_µ²] / [0.005² − (σ_W/W)² − (σ_L/L)²]
```

With the worst g_m/I_D in the table the estimated spreads at the chosen areas
are 0.463% LV and 0.419% HV. Changing W/L changes inversion level and g_m/I_D,
so re-evaluate the derivative and run the local models on the implemented
geometry. The complete cell also includes cascode, switch and local bias
errors. The [array yield test](../target-spec.md#3-static-yield-experiment)
uses the implemented array with this local mismatch and with mismatch in its
shared bias devices. [LV coefficients][lvm] · [HV coefficients][hvm] ·
[LV wrapper][lvwrap] · [HV wrapper][hvwrap]

## Decoder crossing and voltage limits

The LV path uses two inverters per complementary signal. The HV path uses the
1.2 V complementary outputs to drive two HV NMOS pulldowns into a cross-coupled
HV PMOS latch, then one HV inverter on each output. The latch and its buffers
use 2.70 V. A 1.2 V output directly driving a high-side HV input stage would
neither supply the required high level nor isolate the decoder from that rail.

The transient fixture below applies simultaneous, opposite, 100 ps ramps.
Exchange 50 and 60 fF loads between the two gates to represent a routed unary
driver with unequal fanout capacitance. At each decoder rail, process and
temperature, compare the two interpolated half-drive crossings on each edge.
The LV worst skew is at sf, 125 °C, 1.08 V. The HV worst is at ss, 125 °C,
1.32 V. These probes start at the decoder outputs. Clock-to-Q variation,
inter-group wiring are excluded, so these values do not show compliance with
the 100 ps limit. That is graded on the complete
[clock-to-gate path](../target-spec.md#1-pins-clock-and-qualification-corners);
actual current crossover enters the independent 60 dBc SFDR test.

- **LV.** The process specification lists 1.65 V gate-source at 125 °C.
  The LV card sets gate, drain and body SOA thresholds to 1.6 V and documents
  a 1.5 V maximum drain-source modeling range. The largest driver |V_GS| in
  the transient probe is **1.370 V** including overshoot. The largest static
  array-device |V_GS| is 0.983 V. In the implemented design capture peak
  |V_GS|, |V_GD|, |V_GB|, |V_DS|, |V_DB| and |V_SB| at all devices during
  supply ramp, steady operation and simultaneous switching over PVT. Remain
  within both the process and model limits. [Process spec §§2.1–2.3][proc] · [LV card][lvcard]
- **HV.** IHP lists 3.3 V **maximum at 27 °C** for NMOS L ≥0.6 µm and
  PMOS L ≥0.5 µm. The HV card lists 3.3 V as the drain-source modeling limit
  but sets VGS/GD/GB/DS_MAX to **3.0 V** and VDB/SB_MAX to **1.6 V**.
  A full-swing 3.3 V driver already exceeds the gate threshold by 0.30 V
  before overshoot. A +10% rail would reach 3.63 V. Even with a 2.70 V
  driver rail, the latch undershoots ground and its PMOS reaches **3.025 V**
  |V_GS|. The array's static peak |V_GS| is 1.758 V. Static |V_SB| also
  reaches 1.758 V, above the card's 1.6 V threshold. An off NMOS with
  drain at 3.30 V, gate and bulk at ground sees both 3.30 V |V_GD| and
  3.30 V |V_DB|. Treat the HV performance column as a comparison outside
  those SOA thresholds. Reconsidering HV requires a qualified terminal-stress
  envelope over temperature and a protected array/driver topology. The model
  wrappers default SWSOA to zero, so silence in a simulator log cannot
  establish compliance. [Process spec §§2.4–2.6][proc] · [HV card][hvcard]

## Reproducing the probes

The fixtures are [`sim/supply_probe/fixtures/`](../../sim/supply_probe/fixtures/):
the grid definition and the DC and transient deck templates, composed by
[`probe.py`](../../sim/supply_probe/probe.py). Commands are in the
[simulation recipe](../../sim/README.md#dr-0001-supply-probes). The record uses
IHP-Open-PDK v0.3.0, commit `5cccb161f7492697cfa52eb14dc03beb00bdca9e`, PSP
103.6, LV card revision 200310, HV revision 210511, ngspice 47 and
OpenVAF-Reloaded v24.0.3mob, with the nominal `mos_tt/ss/ff/sf/fs` sections.
[Release][pdk] · [LV corners][lvc] · [HV corners][hvc] · [Model build][build]

**DC method.** The diode-connected cascode replica has its source at 0.20 V
(LV) or 0.35 V (HV). With OUT at VDD−75 mV, the source gate is swept down from
0.95 V in 0.5 mV steps and interpolated where the output current equals one
unit. That bias is held while OUT covers VDD−150 mV to VDD. At each voltage an
operating point supplies node voltages and PSP `vdss`, `gm` and `gds`, and
`tf i(Vout) Vout` gives the pin resistance. The search continues to 0 V: the
solved LV gate bias ranges from 41 to 240 mV (385 to 669 mV for HV). The LV
low end, at ff and 125 °C, is a constraint for the bias design in #3.

**Transient method.** Simultaneous opposite 100 ps ramps drive the first stage
and 50 and 60 fF loads are exchanged between the gates. Propagation is measured
from the 50% point of the input ramp. Skew is the difference between the two
half-drive crossings. Stress is the peak absolute voltage of each terminal pair
of each transistor over the whole transient.

### Changes from the drafting probes

The drafting probes used OpenVAF-Reloaded v24.0.1mob and were not committed.
The recorded values agree with the draft at the precision quoted above, with
these differences:

| Quantity | Draft | Recorded |
|---|---:|---:|
| Largest source g_m/I_D, LV | 33.36 V⁻¹ | 33.35 V⁻¹ |
| Largest source g_m/I_D, HV | 25.23 V⁻¹ | 25.22 V⁻¹ |

Neither changes a sizing estimate at its quoted precision. The record also
reports two things the draft did not state: the solved gate-bias range above,
and HV static |V_SB| of 1.758 V against the card's 1.6 V threshold.

[pdk]: https://github.com/IHP-GmbH/IHP-Open-PDK/releases/tag/v0.3.0
[proc]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf
[build]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/verilog-a/openvaf-compile-va.sh
[lvc]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib
[hvc]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/cornerMOShv.lib
[lvcard]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moslv_parm.lib
[hvcard]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moshv_parm.lib
[lvm]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moslv_mismatch.lib
[hvm]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moshv_mismatch.lib
[lvwrap]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moslv_mod_mismatch.lib
[hvwrap]: https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moshv_mod_mismatch.lib
