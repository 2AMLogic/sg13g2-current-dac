# SG13G2 differential current-steering DAC

Status: RATIFIED in part. Only rows marked RATIFIED in the table are ratified.

This macro accepts a registered 10-bit sample every 10 ns and sinks current from
two 50 Ω loads. Its intended use is a modest-swing, baseband differential output
on a 1.2 V mixed-signal chip. At nominal full scale each pin moves 100 mV and the
differential signal spans 200 mV peak to peak. The targets below are acceptance
limits for ratified rows and candidates for proposed rows. Stretch values are objectives for a later design. The supply choice and
cell-sizing estimates are in [DR-0001](decision-records/DR-0001-supply-and-unit-cell.md).

| Parameter | Target | Stretch | Test | Status |
|---|---|---|---|---|
| Resolution & segmentation | 10 bits, 6 unary + 4 binary, two 50 Ω loads | 12 bits | §§1, 3 | RATIFIED |
| Update rate | 100 MS/s | 200 MS/s | §1 | RATIFIED |
| Analog / digital supplies | Common 1.20 V ±10%, `sg13_lv` array and decoder | — | §1, DR-0001 | proposed |
| Full-scale current per output | 2.000 mA nominal, 1.8–2.2 mA loaded | — | §1 | RATIFIED |
| Static linearity | Peak absolute INL and DNL ≤0.5 LSB jointly in ≥99.7% of arrays | ≤0.25 LSB | §§2–3 | RATIFIED |
| SFDR near 0.45 × f_clk | ≥60 dBc | ≥70 dBc | §4 | RATIFIED |
| Unit-cell DC output impedance | ≥100 MΩ over the compliance window | ≥150 MΩ | §2, DR-0001 | proposed |
| Source gate area & local mismatch | ≥800 µm² per unit, source current σ/mean ≤0.50% | — | §3, DR-0001 | proposed |
| Active power at full scale, 100 MS/s | ≤8.0 mW | — | §5 | RATIFIED |
| Macro area | ≤1.60 mm² | ≤1.40 mm² | §5 | proposed |

Four rows stay `proposed` until their evidence is recorded in `sim/`:

| Proposed row | Evidence needed before ratification |
|---|---|
| Analog / digital supplies | Runnable testbench and records for the DR-0001 LV/HV comparison |
| Unit-cell DC output impedance | Runnable testbench and records of the complete selected unit over PVT |
| Source gate area & local mismatch | Unit-cell Monte Carlo (§3 step 1) on the sized cell |
| Macro area | A floorplan or layout that supports the unit pitch and periphery |

Ratified rows still apply their test conditions, including the §1 rail values and
the LV library. Those conditions come from the proposed supply choice. Changing
the supply or device family reopens the ratified rows for review. Independently
of the proposed impedance row, the ratified static-linearity row is scored with
the measured Z_u (§2).

## 1. Pins, clock and qualification corners

- Connect each load from the common supply to its own output. Use ideal 50 Ω
  resistors and 1 pF external shunt capacitance per pin for timing and SFDR.
  Include on-macro extracted parasitics in addition to that load. Positive
  current flows **into** the macro. Increasing the code steers more current to P.
- Drive the reference input with 16 nominal unit currents, 31.2805 µA ±2%
  including temperature drift. The external reference generator can use the
  sibling bandgap and opamp. The bandgap's target supply is 3.3 V and its
  untrimmed spread exceeds the DAC's full-scale tolerance. The reference pin
  makes its supply and accuracy explicit integration requirements.
  [Bandgap specification](https://github.com/2AMLogic/sg13g2-bandgap/blob/764c3b36fdf3c24d4134fb03b290455457938b81/README.md#L93-L104)
- The **PVT grid** is the Cartesian product of IHP `mos_{tt,ss,ff,sf,fs}`,
  −40, 27, 125 °C, and 1.08, 1.20, 1.32 V (45 points). Use the LV library in
  DR-0001. Both supply pins track the same rail. Test the nominal reference
  and both tolerance extremes for current-dependent checks. Identify the
  process, temperature, supply, reference and model revision with each result.
- At code 1023 measure the settled P load current. At code 0 measure M. Each
  must meet the full-scale range without per-die adjustment. The ±10% budget
  allows ±2% reference error, ±6% on-macro ratio/bias error and ±1% load and
  leakage error. Even the upper product, 1.02 × 1.06 × 1.01 = 1.092, fits.
  Also sweep each output from the rail down by 150 mV. The largest specified
  load drop is 2.2 mA × 50 Ω = 110 mV, leaving 40 mV of compliance allowance.
- Resolve the upper six bits into 63 ordered groups of 16 physical units and
  the low bits into groups of 1, 2, 4 and 8. Clock all groups with one fixed
  sample latency. Exhaust the 1,024 input words in the decoder and check the
  group enables and weights. This truth-table check is independent of PVT.
- Use rising edges, 50% clock duty, 100 ps input rise/fall times, 1 ns data
  setup and 0.3 ns hold at the macro pins. Close setup and hold at 10 ns
  including 0.2 ns clock uncertainty. Use the PDK slow/typical/fast LV timing
  libraries at their characterized conditions and the transistor PVT grid for
  the loaded drivers and array. Exercise both directions of every unary carry
  and the 0 ↔ 1023 step. From the edge launching the output, settle to within
  0.5 differential endpoint LSB of the final DC value by 9 ns and stay there
  until the next edge. Changing switch gates must meet a 100 ps skew limit,
  measured as below.
- **Clock-to-gate skew.** At all 45 PVT points simulate at transistor level the
  complete path from the macro `clk` pin to every switch gate: clock buffers,
  output registers, any logic after them, drivers and gate loads, using the
  implemented netlist and extracted parasitics after layout. The decoder's
  standard cells use the same MOS corner, temperature and rail as the array,
  including `sf` and `fs`. Apply one `clk` edge with the specified input ramp
  and the old and new codes set up before it. For each transition time every
  changing gate's last 50%-rail crossing from that edge. Skew is the latest
  minus the earliest time over all changing gates, rising and falling, in all
  groups. It therefore includes clock distribution, clock-to-Q, decode,
  routing, driver and complementary differences. Cover both directions of all
  63 unary carries and 0 ↔ 1023. Ideal simultaneous driver inputs or separate
  timing-library corners do not satisfy this test.
- Supply, timing, full-scale, impedance, power and SFDR limits are deterministic
  PVT tests (local mismatch disabled). The unit-spread and static-yield rows
  have their own Monte Carlo tests below. Physical dimensions are checked once
  against the layout.

## 2. Endpoint linearity under load

Let N = 1023, k = 0…N and R = 50 Ω. Let S_P and S_M be sums of *unloaded*
unit currents at zero load drop, steered according to the same die and code.
For a selected unit with output resistance Z_u, a pin drop R I reduces its
current by R I / Z_u. Summing the k or N−k conductances gives

```text
I_P(k) = S_P(k) / (1 + R k / Z_u)
I_M(k) = S_M(k) / (1 + R (N−k) / Z_u)
D(k)   = I_P(k) − I_M(k) = (V_M(k) − V_P(k)) / R
```

Use the lowest positive incremental resistance dV_pin/dI_pin of **one complete
selected unit**, including cascode and switch, at the PVT point, over the
150 mV window on both outputs. Sweep the opposite pin over the same range.
A zero or negative incremental resistance fails. For unequal characterized
cells replace count/Z_u with the sum of the selected conductances. Extracted
DC currents can be scored directly with the two resistors connected.

For each rising trace F = I_P, −I_M, D use its own endpoint LSB below.
The nominal ideal LSBs are about 1.955 µA per leg and 3.910 µA differential.
An invalid sample or a nonpositive slope fails the draw.

```text
h        = (F(N) − F(0)) / N
INL(k)   = (F(k) − F(0)) / h − k             k = 0…1023
DNL(k)   = (F(k) − F(k−1)) / h − 1           k = 1…1023
```

For equal units put a = R/Z_u. The P-leg INL is E(k) = a k(N−k)/(1+a k).
The other rising leg has INL −E(N−k), and the differential INL is
[E(k)−E(N−k)]/2. The per-leg half-LSB bound gives
Z_u ≥ max_k R k [2(N−k)−1] = 26.13765 MΩ, rounded up to the draft's
26.2 MΩ. There it costs 0.49881 LSB on P and only 0.00018723 LSB on D.
Scoring the legs as well as D exposes pin errors that cancel in the differential
output. [Origin of the draft floor, Sky130 §6](https://github.com/2AMLogic/sky130-current-dac/blob/38b97b4cabdae3e784f6e73da92251a4266cf7c0/spec/target-spec.md#6-scoring-inl-and-dnl)

At the 100 MΩ floor the largest per-leg impedance errors are
0.130783 LSB INL and 0.000511 LSB DNL. The differential INL is 0.0000129 LSB.
This leaves about 0.369 LSB of per-leg INL for mismatch and gradient. The
draft 40.4 MΩ stretch is below the new floor. The 150 MΩ stretch reduces
the per-leg term to 0.0872 LSB. Use the joint test
below to combine errors with the actual endpoint slope in each draw.

## 3. Static yield experiment

1. Hold global process fixed at each grid point. At each reference current
   measure source-only and complete selected-unit DC current in at least
   1,000 independent local draws (`mos_<corner>_mismatch`, fixed replica
   biases, both switch selections at the rail and at 150 mV drop). For the
   source-only test, reproduce its nominal terminal voltages and vary only
   that device. For the complete unit, enable local variation on all source,
   cascode and switch instances. Compute
   sample standard deviation divided by the mean. The worst source value must
   meet 0.50%. Inspect the aggregate drawn W × L of the current-setting
   devices per 1-LSB unit. The cascode and switch gates do not count.
2. At each PVT/reference point also extract, with local mismatch disabled, the
   zero-load-drop current of every physical site from the implemented netlist
   (the extracted netlist after layout), in both switch selections:
   I_nom,j,P and I_nom,j,M. These retain systematic differences between sites
   and groups, such as ratio, replica or bias-distribution errors. Divide them
   all by one common number, the mean over the 1,023 active sites and both
   selections, to give m_j,P and m_j,M. Do not renormalize by group or site.
   Before an implementation exists, planning calculations use m = 1.
3. For the array calculation draw 1,023 independent zero-mean Gaussian
   fractional errors per die. Use σ = max(0.0055, worst measured complete-unit
   spread at this condition). The 0.55% planning value allows 0.50% source
   spread plus 0.23% independent local error from the remaining path in
   quadrature. Common reference gain is shared across the die. Keep the same
   physical errors through all codes and both outputs, including binary carries.
4. Use a 32 × 32 grid with row-major site j = 32r+c and centered coordinates
   (x,y) = (c−15.5,r−15.5) in pitches. Site 495 is the 1-LSB cell and its
   mirror 528 is a dummy. List (j,1023−j) in increasing j from 0 to 511,
   skipping 495. Give the first 1, 2 and 4 **pairs**, successively, to binary
   weights 2, 4 and 8. Partition the remaining 504 pairs in order into 63
   unary groups of eight pairs. At k select the first floor(k/16) unary groups
   and the binary groups enabled by k mod 16 for P. M takes every other active
   site. Check the actual placed coordinates and switching order again after layout.
5. Add a fixed **0.50% peak-to-peak linear current gradient** across the
   projected array width. For θ = 0°, 45°, 90°, 135° and s = −1,+1, use
   g_j = s × 0.0025 (x cos θ + y sin θ) / [15.5 (|cos θ|+|sin θ|)].
   Include a ninth case with g_j = 0. These are design stress assumptions.
   The paired placement cancels a linear gradient, so these cases do not stress
   quadratic or thermal gradients.
   A unit selected to output q ∈ {P, M} contributes
   I_u m_j,q (1 + ε_j + g_j) to S_q. The paired groups cancel the linear
   term. For the unpaired LSB, |g_495| ≤ 0.00008065, about 0.000081 per-leg
   LSB before loading. Record extracted bias gradients and IR drop separately
   and include them in the post-layout transfer when available.
6. Score 10,000 whole-die draws per PVT/reference/gradient case with §2.
   Generate standard normals in row-major active-site order (skip the dummy),
   using NumPy PCG64 seed 1302, restarting the stream for each condition so
   that the same random dies see every stress. A draw passes only when **all
   three traces** meet both absolute peak limits across all their codes.
   A case passes with **at most 20 failed draws**. The one-sided 95% exact
   binomial upper bound on the failure probability is 0.29049% for 20 and
   0.30226% for 21. Compare each case separately with 0.3%. Record counts,
   worst draw, trace, code and both peaks. Keep failed draws in the denominator.

**Worked score.** With equal currents, zero gradient and Z_u = 100 MΩ, normalize
current by I_u. At k = 511 the P and M currents are 510.869473 and 511.868962.
At k = 512 they exchange. The differential endpoints are ±1022.477003 and
h = 1.998977523. The differential INLs at 511 and 512 are +3.27×10⁻⁸ and
−3.27×10⁻⁸ LSB, so DNL(512) is −6.54×10⁻⁸ LSB. The largest absolute errors
on any trace anywhere in this draw are 0.130783 INL and 0.000511 DNL. It passes.
A draw with 0.49 LSB peak INL but 0.51 LSB peak DNL on M fails once.

As a budget check, applying steps 3–6 with m = 1 at the assumed floors of 100 MΩ and
0.55% gave one failed die in 10,000 in each of the nine gradient cases.
The largest peak across those draws was 0.5071 LSB on P. This calculation
checks the allocation. Qualification needs the PVT-specific inputs from steps 1 and 2.

**Scorer regression.** Set m = 1.04 on the 15 binary-weighted units and 1 on
the unary units (both selections), use Z_u = 100 MΩ, zero gradient and zero
random error. The P-leg DNL at code 16 must be −0.60004 LSB, so the case
fails. With σ = 0.0055 and seed 1302 all 10,000 draws must fail. A scorer that
passes either case has discarded the systematic error.

## 4. In-band SFDR

At 100 MS/s repeat 4,096 codes k[n] = floor(512 + 511.5 sin(2π·1843n/4096)),
saturating to 0…1023. This is a full-scale coherent sine at 44.995117 MHz.
Keep the clock, switch transitions and loads active. Discard startup and at
least two complete periods. Uniformly sample V_M−V_P at 32 samples per clock
over the next complete period (131,072 samples). Limit transient timestep to
T_clk/128 or smaller and interpolate onto that uniform time grid.

Use a rectangular window, no averaging, and the one-sided amplitude FFT.
Bin 1843 is the carrier. Search bins 1…2048 inclusive, excluding only 1843.
Count every in-band spur including harmonics and their folded products.
Report 20 log10(carrier amplitude / largest spur amplitude), the spur bin,
frequency and worst PVT point. The 50 MHz bandwidth excludes the first DAC
image above Nyquist. Halve the maximum timestep and double the sample rate
at the limiting point to confirm the result within 0.2 dB and on the same
side of 60 dBc. The stretch uses the same measurement at 70 dBc.

## 5. Power and area boundaries

**Power.** After settling, average the sum of instantaneous power delivered to
all DAC supply and reference pins and the two pull-up loads. Meter each supply
branch once, including the load current path from VDD through the 50 Ω and the
array. Include bias, replica, amplifier if used, decoder, clock buffers, switch
drivers, short-circuit current and leakage. Exclude the external controller,
reference generator losses upstream of the reference pin, pads and board.
Take the largest mean over 4,096 clocks with code held at each full-scale
endpoint, alternating 0/1023 every clock, and the §4 sine, at every §1 point.
At 1.32 V the current path costs up to 2.904 mW. Allow 1.80 mW for local
bias and leakage, 0.043 mW at the reference pin and 2.614 mW for switching
(15 pF effective switched capacitance × 1.32² V² × 100 MHz). The remaining
0.639 mW is margin in the 8.0 mW target.

**Area.** Measure width × height of the final DRC-clean, LVS-matched hard
macro boundary. Include active and dummy units, matching space, taps, guards,
power grid, local bias/reference receiver, decoder, buffers, routing, pins and
internal whitespace. External reference generation, terminations, pad ring
and top-level keep-out are outside the boundary. The source gates alone need
0.8184 mm² (1,023 × 800 µm²). At an assumed 36 µm pitch the 32 × 32 grid
occupies 1.3271 mm². Allow 0.22 mm² for periphery and routing beyond the
array and 0.0529 mm² margin. The draft's 0.35 mm² comparison and 0.22 mm²
stretch fall below the source gates alone. A smaller pitch or less periphery
would be needed for the revised 1.40 mm² stretch.

## Ratification

The merge of the ratifying PR ratifies the rows marked RATIFIED. The PR is the
review record. Independent EE and market reviewers each record a verdict against
the reviewed head SHA, as set out in [CLAUDE.md](../CLAUDE.md). A push starts a
new review cycle. A proposed row is ratified by a later PR that records its
evidence. Circuit and layout qualification follow.
