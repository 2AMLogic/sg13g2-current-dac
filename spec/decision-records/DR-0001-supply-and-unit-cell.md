# DR-0001 · Supply and unit cell

Status: proposed

The comparison below reports sizing probes run while drafting. No runnable
testbench or `sim/` record of them is committed, so the numbers are not yet
evidence and this decision is not ratified. Ratification needs the probes
recorded through `sim/harness/` with the toolchain pinned in
[`sim/README.md`](../../sim/README.md).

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
  |V_GS|. The array's static peak |V_GS| is 1.758 V, but an off NMOS with
  drain at 3.30 V, gate and bulk at ground sees both 3.30 V |V_GD| and
  3.30 V |V_DB|. Treat the HV performance column as a comparison outside
  those SOA thresholds. Reconsidering HV requires a qualified terminal-stress
  envelope over temperature and a protected array/driver topology. The model
  wrappers default SWSOA to zero, so silence in a simulator log cannot
  establish compliance. [Process spec §§2.4–2.6][proc] · [HV card][hvcard]

## Reproducing the probes

Use IHP-Open-PDK v0.3.0, commit `5cccb161f7492697cfa52eb14dc03beb00bdca9e`,
PSP 103.6, LV card revision 200310 and HV revision 210511. Use ngspice 47
and the PDK's own `psp103.va` compiled with OpenVAF-Reloaded v24.0.1mob
and `-D__NGSPICE__`. Use the nominal `mos_tt/ss/ff/sf/fs` sections for this
comparison. [Release][pdk] · [LV corners][lvc] · [HV corners][hvc] · [Model build][build]

That compiler is older than the v24.0.3mob pinned by the
[simulation recipe](../../sim/README.md). The numbers in this record were
produced with v24.0.1mob and have not been re-run with v24.0.3mob, so following
the recipe does not reproduce this setup. The `sim/` records required before
the supply and impedance rows can be ratified must use the pinned compiler and
replace these probe values where they differ.

In the DC deck substitute the file paths, corner section and NMOS subcircuit
(`sg13_lv_nmos` or `sg13_hv_nmos`). Use the dimensions and array rails in
the comparison table. IU is the current per unit in amperes. The diode-connected
cascode replica has its source at VB = 0.20 V (LV) or 0.35 V (HV). First
set OUT to VDD−75 mV and sweep Vg down from 0.95 V in 0.5 mV steps.
Interpolate the source-gate voltage where −I(Vout) = IU. Hold it fixed while
sweeping Vout from VDD−150 mV to VDD. At each of the same 31 DC output
voltages, run ngspice `tf i(Vout) Vout`. The pin impedance in ohms is
`-1/transfer_function`, using the voltage source's current sign. Compare with
the adjacent 5 mV sweep secants as a check on numerical convergence.

```spice
SG13G2 DC unit sizing fixture
.control
pre_osdi @OSDI@
.endc
.lib @LIB@ @CORNER@
.temp @TEMP@
.options num_threads=1 itl1=500 itl2=250 reltol=1e-6 abstol=1e-14 vntol=1e-8
Vg gate 0 @GATE@
Irep 0 bias @IU@
Vb rep 0 @VB@
Xrep bias bias rep 0 @NMOS@ w=2u l=1u
X1 mid gate 0 0 @NMOS@ w=10u l=10u m=@M@
X2 tail bias mid 0 @NMOS@ w=2u l=1u
X3 out on tail 0 @NMOS@ w=1.2u l=@LSW@
X4 other 0 tail 0 @NMOS@ w=1.2u l=@LSW@
Von on 0 @DRIVE@
Vother other 0 @VDD@
Vout out 0 @OUT@
@SWEEP@
.end
```

Read V_DS from the node voltages and `vdss`, `gm`, `gds`, `ide` from the
underlying PSP instances, e.g. `@n.x1.nsg13_lv_nmos[gm]`. For the gate-bias
search use reltol 1e−5, abstol 1e−13 A, vntol 1e−7 V. The tighter deck
settings apply to the output sweep.

For the transient deck tie NMOS bulks to ground and PMOS bulks to HI.
Use the plain two-inverter first stage for LV or the cross-coupled first
stage for HV. The output inverters use W_N/W_P = 2/4 µm. All LV driver
lengths are 0.13 µm, all HV driver lengths 0.60 µm. Use the same model
include, OSDI load and temperature as above. Set HI to the decoder rail for
LV or 2.70 V for HV, and DEC to 1.08, 1.20, 1.32 V in both comparisons.

```spice
Vhi hi 0 @HI@
Vr r 0 pulse(0 @DEC@ 5n 100p 100p 4.9n 10n)
Vs s 0 pulse(@DEC@ 0 5n 100p 100p 4.9n 10n)
.subckt inv q d hi
Xn q d 0 0 @NMOS@ w=2u l=@L@
Xp q d hi hi @PMOS@ w=4u l=@L@
.ends inv
* LV first stage
Xa a r hi inv
Xb b s hi inv
* For HV replace Xa and Xb with the four lines below
* Xan a r 0 0 sg13_hv_nmos w=6u l=0.60u
* Xbn b s 0 0 sg13_hv_nmos w=6u l=0.60u
* Xap a b hi hi sg13_hv_pmos w=1u l=0.60u
* Xbp b a hi hi sg13_hv_pmos w=1u l=0.60u
Xgp gp a hi inv
Xgn gn b hi inv
Cp gp 0 @CP@
Cn gn 0 @CN@
.options num_threads=1 reltol=1e-5
.tran 10p 14n
```

Use a 50% input threshold for propagation delay. For skew, take the absolute
difference between GP and GN crossing HI/2 after each transition. Record the
maximum across both edges and both load permutations. For stress, take the
maximum absolute gate-to-source difference across the individual transistors
over the entire transient.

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
