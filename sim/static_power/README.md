# Held-endpoint bias and leakage estimate · 2026-12-31

The largest modeled local subtotal is **0.01138 mW**, leaving **+1.78862 mW**
of the 1.80 mW allowance. It occurs at ff, 27 °C, 1.32 V, 31.90611 µA,
P selected (M gives the same result to the precision shown). The DC runs cover
both full-scale endpoints at all 135 PVT/reference points in [§1 of the target
spec](../../spec/target-spec.md#1-pins-clock-and-qualification-corners).

| Supply branch | Maximum (mW) | Conditions at maximum | Allowance (mW) | Signed headroom (mW) |
|---|---:|---|---:|---:|
| Local bias and leakage | 0.01138 | ff, 27 °C, 1.32 V, 31.90611 µA, P | 1.80 | +1.78862 |
| Reference pin, including receiver | 0.02083 | ss, −40 °C, 1.08 V, 31.90611 µA, P | 0.043 | +0.02217 |
| Both pull-ups, including deselected current | 2.71768 | ff, 125 °C, 1.32 V, 31.90611 µA, M | 2.904 | +0.18632 |

At the local maximum, the follower draws 0.01110353 mW. The decoder estimate
adds 0.00027859 mW and the high switch gates draw 0.00000062 mW. The result
is a pre-layout static estimate. The 15 pF switching assumption, short-circuit
loss, internal leakage of future clock buffers and switch drivers, and the
clocked full-scale and sine tests remain open. Active power stays proposed.

## Analog operating points and branch accounting

The [endpoint table](records/20261231/endpoints.csv) has one row per selection
at each combination of tt/ss/ff/sf/fs, −40/27/125 °C, 1.08/1.20/1.32 V and
30.65489/31.28050/31.90611 µA. Code 1023 selects P and code 0 selects M.
Both outputs have a 50 Ω pull-up to the same rail. The selected pin settles
97.832–102.942 mV below the rail and the deselected pin 0.0055–0.882 µV below it.

The [DC fixture](endpoint.spice.in) reruns the
[exported bias network](../bias-network/corners/20261231-040434-cb73ce5/bias_network.spice)
and [unit cell](../bias-network/corners/20261231-040434-cb73ce5/lsb_cell.spice)
with nominal devices and ideal interconnect. All 1,023 active units see the
same terminal voltages at an endpoint. For one representative cell each
pull-up is therefore 1,023 × 50 Ω. Multiplying its signed pin current by
1,023 recovers the array current at that solved voltage. Two controlled
sources draw 1,022 additional copies of the signed source- and cascode-gate
currents from VBIAS and VCAS. This solves array loading and the bias loop
together. The estimate omits dummy leakage.

| CSV fields | Meaning and accounting |
|---|---|
| `p_v`, `m_v`, `vbias_v`, `vcas_v` | Settled pin and bias voltages in V. VCAS is the IREF pin voltage. |
| `p_a`, `m_a`, `pullups_mw`, `deselected_pullup_mw` | Currents in A from VDD through the two loads into the array. VDD × (I_P + I_M) includes both resistors and the cell paths. The deselected share is VDD × I_M for P selection and VDD × I_P for M selection. It stays entirely in the pull-up row. |
| `receiver_a`, `follower_gate_a`, `array_vcas_a` | Three signed currents from IREF into the receiver stack, follower gate and array cascode gates. The fixture splits the original common node with zero-volt meters and checks that these currents sum to the applied IREF. |
| `reference_mw`, `receiver_mw` | Charge VCAS × IREF once to the reference allowance. VCAS × receiver current is the receiver's share of that pin power. A negative cascode-gate current returns charge to IREF. Upstream reference generation is outside the boundary. |
| `follower_a`, `array_vbias_a`, `follower_mw` | The VDD meter on the follower includes the tail and signed VBIAS gate load. VDD × follower current enters the local allowance once. |
| `gp_a`, `gm_a`, `switch_gate_mw` | Signed currents delivered by the ideal gate drivers to all P and M switch gates. The high gate bank draws power at VDD, the low bank at 0 V. |
| `local_mw`, `local_headroom_mw`, `reference_headroom_mw` | Local = follower + switch gate + decoder, all in mW. Headroom is the respective allowance minus its modeled draw. |

The new follower current is 2.196–8.412 µA. The earlier one-cell rail/rail
measurement gave 2.192–8.370 µA. With both pull-ups connected, array VBIAS
current is +4.108 to +44.519 nA and array VCAS current is −0.056 to +1.380 nA.
These currents use the solved cell terminal voltages. The earlier stability
fixture clamped them. Deselected current for 1,023 units is +0.111 to
+17.635 nA in both selections. [Earlier bias record](../bias-network/records/20261231-044259-97a77d6.md)

As a scaling check, two P endpoints were also run with 1,023 separate cell
instances, 50 Ω pull-ups, unity current readout and zero extra gate-current
copies. At tt/27 °C/1.20 V/31.28050 µA, the follower drew 5.78792 µA
(5.78822 µA reduced). At the local maximum it drew 8.41121 µA
(8.41176 µA reduced). The selected-pin voltage agreed within 23 nV at both
points.

## Decoder inventory and unmatched conditions

Yosys maps the [registered RTL](../../rtl/thermometer_decoder.v) once against
the typical LV library. The [mapping commands and leakage calculation](decoder.py)
use the same netlist at all corners. Its 169 cells include 67
`sg13g2_dfrbpq_1` flip-flops (63 unary and four binary outputs), one shared
tie-high for their inactive resets, and 101 combinational cells. The mapped
netlist passed the [registered decoder test](../../verification/test_decoder.py)
for all 1,024 input words using the PDK functional cell models. The
[inventory](records/20261231/decoder.csv) lists each cell type, count and
per-instance leakage in pW at each characterized condition.

| CSV key | Liberty file under `ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/` | Decoder sum (µW) |
|---|---|---:|
| typ | sg13g2_stdcell_typ_1p20V_25C.lib | 0.053757 |
| slow | sg13g2_stdcell_slow_1p08V_125C.lib | 0.278591 |
| fast | sg13g2_stdcell_fast_1p32V_m40C.lib | 0.113682 |

All three libraries report revision 0.1.4 and specify 1 pW per leakage unit. Each instance takes the largest
of its `cell_leakage_power` and conditional `leakage_power().value` entries.
The tie-high has a single scalar. This permits independent worst listed
states for every cell, including both clock phases and register states.
Summing count × pW and multiplying by 10⁻⁹ gives `decoder_mw`.

Each endpoint identifies its `decoder_lib` and `decoder_basis`. Of the 45
transistor PVT points, ss/125 °C/1.08 V and ff/−40 °C/1.32 V match exactly.
For tt/27 °C/1.20 V the typical file matches process and voltage and is 2 °C
cooler. For the other 42 points, including every sf and fs point, the estimate
takes the largest of the three characterized decoder sums. This avoids
assuming a leakage ordering for mixed corners or extrapolating temperature
and voltage from three samples. Leakage at those uncharacterized conditions
can exceed this proxy.

## Reproduction

The record used Python 3.12.3, ngspice 47 (KLU), Yosys 0.67+post commit
`b8e7da6f40ae8f552c116bf6c359b07c6533e159` and its bundled ABC 1.01.
Both PSP103 OSDI modules match the hashes in the [source fixture
provenance](../bias-network/corners/20261231-040434-cb73ce5/provenance.json).
The MOS sections in `libs.tech/ngspice/models/cornerMOSlv.lib` and all three
Liberty files are from [IHP Open PDK v0.3.0, commit 5cccb16](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/5cccb161f7492697cfa52eb14dc03beb00bdca9e/ihp-sg13g2).

Follow the [model and compiler setup](../README.md#install-the-pinned-models)
and put `yosys` and `yosys-abc` on PATH. From the project root, use a fresh
output directory to regenerate the two tables and print the limiting cases.

```sh
git -C "$PDK_ROOT" sparse-checkout add ihp-sg13g2/libs.ref/sg13g2_stdcell/lib
python3 -m sim.static_power.run sim/static_power/_build/replay
diff -ru sim/static_power/records/20261231 sim/static_power/_build/replay
python3 -m unittest discover -s sim/tests
```
