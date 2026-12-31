# SG13G2 differential current-steering DAC

Status: RATIFIED in part. Only rows marked RATIFIED in the table are ratified.

This macro accepts a registered 10-bit sample every 10 ns and sinks current from
two 50 Ω loads. Its intended use is a modest-swing, baseband differential output
on a 1.2 V mixed-signal chip. At nominal full scale each pin moves 100 mV and the
differential signal spans 200 mV peak to peak. The full scale is fixed, with no
per-die trim. The update rate and 2 mA full scale suit this on-chip baseband use
and do not claim parity with standalone 10-bit DACs. The targets below are acceptance
limits for ratified rows and candidates for proposed rows. Stretch values are objectives for a later design. The supply choice and
cell-sizing estimates are in [DR-0001](decision-records/DR-0001-supply-and-unit-cell.md).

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

[DR-0002](decision-records/DR-0002-unit-targets-and-macro-area.md) ratifies the
two unit-cell rows on these records:

| Ratified row | Record |
|---|---|
| Unit-cell DC output impedance | [305.8 MΩ minimum over PVT](../sim/unit-cell/records/20261230-213129-ad6a2af.md) |
| Source gate area & local mismatch | [900 µm², 0.464% source and 0.478% complete-cell worst σ/mean](../sim/unit-cell/records/20261230-213129-ad6a2af.md); [geometry](../design/README.md) |

Two rows stay `proposed`:

| Proposed row | Evidence needed before ratification |
|---|---|
| Active power | Switched capacitance (clock tree, decoder, drivers, gates, routing), short-circuit current and leakage of the implemented periphery. [Endpoint bias and leakage estimate](../sim/static_power/records/20261231-055419-886bc65.md) |
| Macro area | More margin or a more complete layout than the [floorplan estimate](../layout/README.md): 1.570 mm², see [DR-0002](decision-records/DR-0002-unit-targets-and-macro-area.md#macro-area) |

Ratified rows still apply their test conditions, including the §1 rail values and
the LV library. Those conditions come from the ratified supply choice
([probe record](../sim/supply_probe/records/20261230-203242-27ad8dd.md)). Changing
the supply or device family reopens the ratified rows for review. Static
linearity is scored from the two loaded pin currents (§2).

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
  the loaded drivers and array.
- **Timing vectors.** Simulate both directions of all 63 unary carries,
  0 ↔ 1023, and all 240 ordered changes between different values of the low
  four bits with the upper six bits held at 31 (codes 496–511). These 368
  vectors exercise both loaded-output settling and clock-to-gate skew at
  the conditions below. The two limits also apply beyond this minimum set.
- **Loaded-output settling.** At every PVT/reference point measure
  v(t) = V_M(t) − V_P(t) on the clocked, loaded circuit, including extracted
  parasitics after layout. Let v_DC(k) be its settled differential voltage at
  code k and h = [v_DC(1023) − v_DC(0)]/1023 its positive differential endpoint
  LSB (§2). For every ordered old → new code pair, including a repeated code,
  require |v(t) − v_DC(new)| ≤ 0.5 h **throughout 9 ns ≤ t < 10 ns**, measured
  from the 50%-rail crossing of the rising macro clock edge launching the output.
- To cover a class of pairs, give a conservative upper bound on this peak
  output error over the whole interval for every member. Include the effects
  of simultaneous switching, coupling and residual charge from preceding legal
  updates at 100 MS/s. If starting a transient at old-code DC, add a bound
  for the extra error from reachable initial states. Wherever a bound cannot
  establish a pass, simulate the remaining cases on the loaded circuit.
  Resolve peaks between saved points and include numerical uncertainty in the
  pass decision. Record the classes and bounds, measured cases, and limiting
  error with its conditions. An uncovered or unresolved case cannot qualify.
- **Clock-to-gate skew.** At all 45 PVT points simulate at transistor level the
  complete path from the macro `clk` pin to every switch gate: clock buffers,
  output registers, any logic after them, drivers and gate loads, using the
  implemented netlist and extracted parasitics after layout. The decoder's
  standard cells use the same MOS corner, temperature and rail as the array,
  including `sf` and `fs`. Apply one `clk` edge with the specified input ramp
  and the old and new codes set up before it. For each transition time every
  changing gate's last 50%-rail crossing from that edge. Skew is the latest
  minus the earliest time over all changing gates, rising and falling, in all
  groups, and must be at most 100 ps on every legal change. It includes clock
  distribution, clock-to-Q, decode, routing, driver and complementary
  differences. Ideal simultaneous driver inputs or separate timing-library
  corners do not satisfy this test.
- **Skew coverage.** Different changes can produce each gate's earliest and
  latest crossings. After extraction, identify the coupling between nets of the
  clock-to-gate paths, including unary-to-unary and unary-to-binary pairs.
  At each PVT point bound every gate's earliest and latest crossing over all
  legal changes that move it, accounting for that coupling and any other
  dependence on the old and new codes. Add vectors where needed to establish
  these bounds. Then subtract the smallest earliest bound from the largest
  latest bound over all gates.
- **If that span exceeds 100 ps,** either simulate the remaining code changes
  or divide all legal changes into classes. For each class, take the same span
  over only the gates that can change in it, using crossing bounds valid within
  that class. Changes not in a bounded class must be simulated. Record the
  method, classes and vectors. For every legal change the measured skew or
  its upper bound must be at most 100 ps.
- Supply, timing, full-scale, impedance, power and SFDR limits are deterministic
  PVT tests (local mismatch disabled). The unit-spread and static-yield rows
  have their own Monte Carlo tests below. Physical dimensions are checked once
  against the layout.

**Settling regression.** The [synthetic RC fixture](tests/test_settling.py)
uses both specified loads at 1.20 V and an ideal 2.000 mA full scale. The
currents and changing gates ramp together over 100 ps. Connect P through
40 kΩ to a node with eight 16 fF capacitors, one to each P gate of unary
groups 29–32 and each M gate of groups 33–36 (numbered from 1). On 0 → 1023,
four coupled gates rise as four fall. On 448 → 512, four rise together and
the others stay high. Starting from settled codes, all 368 minimum vectors
stay within 0.170 differential LSB over the grading interval. In both directions of
448 ↔ 512, absolute error is 0.682 LSB at 9 ns and 0.561 LSB just before the
next edge. The settling test must reject the fixture.

## 2. Endpoint linearity under load

Let N = 1023, k = 0…N and R = 50 Ω. For every die and code, find the
settled operating point with **both** loads connected. Let d_q = V_DD − V_q
be the load drop at pin q. Let J_q(k, d_P, d_M) be the total current sunk
at that pin by this die at those drops. The two load equations are

```text
Drops:    d_P = R J_P(k, d_P, d_M), d_M = R J_M(k, d_P, d_M)
Currents: I_P(k) = d_P / R, I_M(k) = d_M / R
D(k) = I_P(k) − I_M(k) = (V_M(k) − V_P(k)) / R
```

Use the loaded circuit directly or solve the two equations using characterized
I–V responses of the implemented circuit. Use the extracted netlist after
layout. In a reduced model, evaluate current at the solved pin voltages and
retain dependence on the other pin, deselected-path leakage, bias coupling and
routing drops wherever the circuit exhibits them. Solve within the
characterized voltage range. Compare the reduced-model pin currents and
endpoint errors against loaded circuit simulations over the qualification
range, including mismatch draws and limiting codes. Record the model and
numerical error bounds on each trace's peak INL and DNL. Refine the model or
score the loaded circuit directly if either bound could change a draw's
classification. An absent settled solution or unresolved sample fails the draw.

For each rising trace F = I_P, −I_M, D use its own endpoint LSB below.
The nominal ideal LSBs are about 1.955 µA per leg and 3.910 µA differential.
An invalid sample or a nonpositive slope fails the draw.

```text
h        = (F(N) − F(0)) / N
INL(k)   = (F(k) − F(0)) / h − k             k = 0…1023
DNL(k)   = (F(k) − F(k−1)) / h − 1           k = 1…1023
```

**Unit impedance.** For the impedance row, measure the minimum
incremental resistance dV_pin/dI_pin of one complete selected unit, including
cascode and switch. At each PVT/reference point sweep the selected pin over
the 150 mV window while stepping the opposite pin over the same window.
Repeat for both selections. A zero or negative incremental resistance fails
that check.

**Planning model.** For a fixed linear unit resistance Z_u and negligible
deselected current, a pin drop R I reduces each selected unit's current by
R I / Z_u. With S_P and S_M the sums of the zero-drop currents, summing
the k or N−k conductances gives

```text
I_P(k) = S_P(k) / (1 + R k / Z_u)
I_M(k) = S_M(k) / (1 + R (N−k) / Z_u)
```

Use this model for the budget and synthetic cases below. Substituting the
minimum measured Z_u from the full sweep can add curvature that cancels a
signed current error. Qualification uses the load equations above with the
actual I–V response.

For equal units put a = R/Z_u. The P-leg INL is E(k) = a k(N−k)/(1+a k).
The other rising leg has INL −E(N−k), and the differential INL is
[E(k)−E(N−k)]/2. The per-leg half-LSB bound gives
Z_u ≥ max_k R k [2(N−k)−1] = 26.13765 MΩ, rounded up to the draft's
26.2 MΩ. There it costs 0.49881 LSB on P and only 0.00018723 LSB on D.
Scoring the legs as well as D exposes pin errors that cancel in the differential
output. [Origin of the draft floor, Sky130 §6](https://github.com/2AMLogic/sky130-current-dac/blob/38b97b4cabdae3e784f6e73da92251a4266cf7c0/spec/target-spec.md#6-scoring-inl-and-dnl)

At the 100 MΩ floor the largest per-leg impedance errors are
0.130783 LSB INL and 0.000511 LSB DNL. The differential INL is 0.0000129 LSB.
This leaves about 0.369 LSB of per-leg INL in the planning budget for mismatch
and gradient. The draft 40.4 MΩ stretch is below the new floor. The 150 MΩ
stretch reduces the per-leg term to 0.0872 LSB. Use the joint test below to
combine errors with the actual endpoint slope in each draw.

## 3. Static yield experiment

1. For the unit-area and spread row, hold global process fixed at
   each grid point. At each reference current measure source-only and
   complete selected-unit DC current in at least
   1,000 independent local draws (`mos_<corner>_mismatch`, fixed replica
   biases, both switch selections at the rail and at 150 mV drop). For the
   source-only test, reproduce its nominal terminal voltages and vary only
   that device. For the complete unit, enable local variation on all source,
   cascode and switch instances. Compute
   sample standard deviation divided by the mean. The worst source value must
   meet 0.50%. Inspect the aggregate drawn W × L of the current-setting
   devices per 1-LSB unit. The cascode and switch gates do not count.
2. Obtain the array's nominal response from the implemented circuit with
   local mismatch disabled. Use the extracted netlist after layout. Preserve
   nominal differences between sites and selections, including ratio, replica,
   bias-distribution and routing errors. To set the gradient scale in step 5,
   measure the zero-drop current I_nom,j,q of every active site j with both
   pins held at the rail. Use code 1023 for q = P and code 0 for q = M.
   If expressing site currents as multipliers m_j,q, use one common scale for
   all sites and selections.
3. For qualification, sample the implemented array and its on-macro bias
   network together at each fixed PVT/reference point. Use the pinned PDK
   local mismatch models and one realization per physical device per die,
   including input-reference receivers, shared replicas and group bias
   devices. Let each shared realization affect all units it feeds through
   the actual bias network. A reduced model must carry the same shared
   random terms through the affected sites and preserve their responses in
   both selections. Keep each die's device errors fixed over every code and
   both outputs. The fixed-replica draws in step 1 characterize the
   isolated unit. The array draws also sample the shared devices.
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
   For each code add the fixed current offset g_j I_nom,j,q at site j's
   selected output q before solving the two loads. Retain the extracted
   bias gradients and IR drop in the post-layout response as well as the
   imposed stress. The geometric pairs cancel this linear term for equal
   nominal currents. For the unpaired LSB, |g_495| ≤ 0.00008065, about
   0.000081 per-leg LSB before loading. Quadratic and thermal gradients are
   outside the scope of the imposed stress.
6. Score 10,000 independent whole-die draws per PVT/reference/gradient case
   with §2.
   Record the model, simulator or sampler version, seed and device-to-draw
   mapping. Reuse the same set of device draws across gradient cases at each
   PVT/reference point. A draw passes only when **all three traces** meet both
   absolute peak limits across all their codes.
   A case passes with **at most 20 failed draws**. The one-sided 95% exact
   binomial upper bound on the failure probability is 0.29049% for 20 and
   0.30226% for 21. Compare each case separately with 0.3%. Record counts,
   worst draw, trace, code and both peaks. Keep failed draws in the denominator.

**Worked planning score.** With equal currents, zero gradient and Z_u = 100 MΩ,
normalize current by I_u. At k = 511 the P and M currents are 510.869473 and
511.868962. At k = 512 they exchange. The differential endpoints are
±1022.477003 and h = 1.998977523. The differential INLs at 511 and 512 are +3.27×10⁻⁸ and
−3.27×10⁻⁸ LSB, so DNL(512) is −6.54×10⁻⁸ LSB. The largest absolute errors
on any trace anywhere in this draw are 0.130783 INL and 0.000511 DNL. It passes.
A draw with 0.49 LSB peak INL but 0.51 LSB peak DNL on M fails once.

**Planning budget.** With I_u = 2.000 mA / 1023, use zero-drop current
I_u m_j,q (1 + ε_j + g_j) and the fixed linear load model in §2. Use
independent Gaussian site errors ε_j with σ = 0.0055, shared across the two
selections of each site. The 0.55% allocation combines 0.50% source spread
and 0.23% remaining independent local error in quadrature. Generate standard
normals with NumPy PCG64 seed 1302, in row-major active-site order within each
die, skipping the dummy. Restart the stream for each gradient. With m = 1
and Z_u = 100 MΩ, this gives one failed die in 10,000 in each of the nine
gradient cases and a largest peak of 0.5071 LSB on P.

The 0.23% term is an assumption with no SG13G2 measurement behind it. It is
less than half the 0.56% that the
[Sky130 budget](https://github.com/2AMLogic/sky130-current-dac/blob/38b97b4cabdae3e784f6e73da92251a4266cf7c0/spec/target-spec.md)
allows for cascode, switch and local bias error, and this budget also has no
quadratic gradient term. The result depends strongly on it. At zero gradient
the same draws give 5 failures at σ = 0.60%, 26 at 0.65% and 156 at 0.75%, the
Sky130 total. The limit is 20. The planning score therefore does not show that
the static linearity row is achievable if the complete cell spreads 0.65% or
more. If steps 1–6 find that, the design must reduce the spread; the row's
limits do not change.

**Scorer regressions.** Before using a scorer for qualification, reproduce
the following synthetic results at zero gradient with the same site order,
loads and endpoint fits. Set deselected current to zero. Use the planning
draws above unless specified.
Run the reference checks, with `spec/requirements.txt` installed, using
`python -m unittest discover -s spec/tests -v`.

- **Systematic current.** With Z_u = 100 MΩ, set m = 1.04 on all 15 binary
  units and m = 1 on the unary units in both selections. With zero random
  error, P-leg DNL at code 16 is −0.60004 LSB. With random error, all 10,000
  dies fail.
- **Loaded I–V.** In P selection set m = 0.9994 on the first 32 unary
  groups and 1.0006 on the other 31. All binary and M-selection m values
  are 1. Give every selected unit a continuous I–V response with
  dI/dd = −1/(1 GΩ) through 110 mV of pin drop d and −1/(100 MΩ) beyond
  110 mV, starting at its perturbed zero-drop current. The largest solved
  drop is about 100.06 mV and **194** dies fail. The shortcut using 100 MΩ
  everywhere gives **2** failures.
- **Shared bias.** With m = 1 and Z_u = 100 MΩ, give each unary unit a
  0.50% independent Gaussian term plus an independent group term with
  σ = √(0.0055² − 0.0050²). Draw the group term once per die for each of
  the 63 unary groups, in decoder order, with a second NumPy PCG64 stream
  seeded at 1303. Binary units keep their 0.55% independent errors. Use the
  same site and group errors in both selections. **1,225** dies fail.
  Assigning the same total variance independently to each unit gives
  **1** failure.

## 4. In-band SFDR

At 100 MS/s repeat 4,096 codes k[n] = floor(512 + 511.5 sin(2π·1843n/4096)),
saturating to 0…1023. This is a full-scale coherent sine at 44.995117 MHz.
At every §1 PVT/reference point keep the clock, switch transitions and both
loads active. Discard startup and at least two complete periods. Record one
whole period in periodic steady state (T = 40.96 µs), including both endpoints.
Save V_M−V_P at the native, uncompressed transient solver points. Place
breakpoints at input edges and limit the maximum timestep to T_clk/128.
Use smaller steps wherever needed to resolve switching glitches, ringing
and their settling tails at the loaded pins.

Measure the continuous-time spectrum of that record with a rectangular
window and no averaging. For bin b, with f_b = b/T and time measured from
the start of the record, the complex coefficient of v = V_M−V_P is

```text
C_b = (1/T) ∫₀ᵀ v(t) exp(−2πi f_b t) dt
```

For example, join adjacent solver points by straight lines. For interval j
let h_j be its duration, m_j its midpoint and Δv_j its ending voltage minus
its starting voltage. Integration by parts gives the exact coefficient of
this interpolant for every nonzero bin using sinc(x) = sin(πx)/(πx).

```text
C_b = [v(0) − v(T) + Σ_j Δv_j sinc(f_b h_j) exp(−2πi f_b m_j)] / (2πi b)
```

Use c = 1843 for the carrier. Search **every** bin b = 1…2048 inclusive
(through 50 MHz), excluding only c. Report 20 log10(|C_c| / max |C_b|)
over those spur bins, the largest spur's bin and frequency, and the worst
PVT/reference point. This measures in-band distortion, including switching
products at the pins. An unfiltered point-sampled FFT can alias out-of-band
energy into these bins or cancel an in-band spur.

At each point halve the maximum timestep (including local limits at edges),
tighten solver tolerances and recompute the coefficients.
For each computed coefficient Ĉ_b, record an upper bound e_b on |Ĉ_b − C_b|
that includes residual startup, solver, interpolation and integration errors.
For example, on a smooth interval with endpoint voltage errors ≤δ_j and
|v″| ≤ M_j, linear interpolation contributes at most
(δ_j h_j + M_j h_j³/12)/T to the coefficient error, including endpoint error.
Sum the interval bounds over the record. A pass at L = 60 dBc (70 dBc for
stretch) requires a positive lower bound on the carrier amplitude and

```text
|Ĉ_c| − e_c ≥ 10^(L/20) × max_{spur bins b} (|Ĉ_b| + e_b)
```

Refine any case whose numerical uncertainty could change its verdict. An
unresolved result cannot qualify. At the limiting point also confirm SFDR
changes by at most 0.2 dB on refinement.

**Scorer regression.** Use the code sequence above with settled P current
2 mA × k/1023 and complementary M current. On each code change, ramp both
currents linearly for 100 ps, starting 466.5 ps after the clock for an
increasing code or 446.5 ps for a decreasing code. Hold the new currents
until the next ramp. With a 50 Ω / 1 pF load on each pin, the largest spur
is bin 410 (10.0098 MHz). The scorer must reproduce **58.4059 dBc** within
0.01 dB and fail the 60 dBc target. Clock-aligned point samples at 32 and
64 samples per clock both give about 61.59 dBc on this same waveform.
The [regression test](tests/test_sfdr.py) integrates the loaded voltage
across both ramps and their 50 ps RC tails.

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
0.639 mW is margin in the 8.0 mW target. The [settled-endpoint estimate](../sim/static_power/records/20261231-055419-886bc65.md)
charges at most 0.01138 mW to local bias and leakage (+1.78862 mW headroom).
It includes the loaded follower, switch-gate leakage and a mapped decoder.
The reference pin supplies the receiver and peaks separately at 0.02083 mW.
Both pull-ups include their deselected current. Most decoder PVT points use
Liberty proxies, and clock-buffer and driver internal leakage still need an
implemented circuit. The 15 pF assumption also stands in for short-circuit
loss. Switched capacitance and short-circuit current still need evidence over
the clocked waveforms, so active power stays proposed.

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

The figures above are the planning allowance. SG13G2 also limits Activ to 65%
of any 800 × 800 µm window, which an unbroken array at a 36 µm pitch exceeds.
The [dimensioned floorplan](../layout/README.md) splits the array around a
central channel and estimates 1.5702 mm².

## Ratification

The merge of the ratifying PR ratifies the rows marked RATIFIED. The PR is the
review record. Independent EE and market reviewers each record a verdict against
the reviewed head SHA, as set out in [CLAUDE.md](../CLAUDE.md). A push starts a
new review cycle. A proposed row is ratified by a later PR that records its
evidence. Circuit and layout qualification follow.
