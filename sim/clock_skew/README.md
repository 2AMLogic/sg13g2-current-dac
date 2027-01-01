# Clock-to-gate skew bench (pre-layout)

This transistor-level transient measures skew from the macro `clk` pin to all
switch gates against the 100 ps limit in [target spec §1](../../spec/target-spec.md#1-pins-clock-and-qualification-corners).
**The 100 ps limit is not yet verified over PVT.** The
[latest fleet attempt](records/20270101-030737-c51ff9a.md) records 45
incomplete points. It also reports a single-corner diagnostic with sampling
bounds at two timesteps. The [earlier full-circuit spot checks](records/20270101-012534-d966743.md)
cover eight PVT points. The [reduced-bench result](records/20270101-004027-5c1fe88.md)
was [superseded](records/20270101-021000-223e0a0.md).

## Circuit

[bench.py](bench.py) instantiates the clock buffer, all 169 cells of the
[mapped decoder](../static_power/records/20261231-055419-886bc65/decoder_mapped.v)
with their PDK transistor subcircuits, and 67 separate switch drivers. Each
flip-flop D pin connects directly to its mapped net. All flip-flops and
drivers share the buffered clock. The driver output PMOS uses two parallel
7.5 µm devices per gate.

The PDK model's device multiplicity represents the parallel
[unit cells](../../design/lsb_cell.sch) within each group. Cells in a group
have common terminal voltages and deterministic models, so their currents
and charges sum at every node. Each unary group has 16 unit loads and the
four binary groups have 1, 2, 4 and 8. Both P and M have 50 Ω / 1 pF external
loads. The [bias network](../../design/bias_network.sch) receives 31.2805 µA.
All devices share a MOS corner, temperature and rail. The bench uses ideal
pre-layout interconnect and supply with mismatch disabled.

## Stimulus and coverage

Four walks directly exercise all 368 required changes at each PVT point.
Two walks cover both directions of all 63 carries. The others divide an Euler
tour of the 240 directed low-nibble changes at codes 496–511. Each walk starts
with 0 → 1023 → 0 to exercise both levels on every gate during scoring. The
table gives coverage over the 368 required changes. Connector transitions
also contribute timing and logic results.

The macro clock has a 10 ns period, 50% duty cycle and 100 ps ramps. After each
rising edge the data pins cross toward the complement of the sampled word at
+0.3 ns. Halfway through the cycle they are set to the complement of the next
word. Each pin then crosses toward its new value at −1 ns, including when
successive words are complementary. The driver launches that sample on the
next rising clock edge.

## Grading and evidence

Every launch window, including the one after the last capture, must hold
exactly one buffered rising clock edge. At each capture the grader checks every decoder D level against the expected
code at the buffered clock's rising 50% crossing. It reports the shortest
observed D-to-clock interval at that point. The gate check verifies the
registered result from every group on the following launch. Skew is the span
of the final 50%-rail crossings over all changing gates. Gate crossing times
are relative to the rising macro clock's 50%-rail crossing.

The grid uses a 100 ps maximum transient step. For each gate, klt records
the interpolated crossing of the analog voltage and a second measurement on
the same solver samples. That measurement compares the voltage to half the
rail, giving samples of 0 or 1. Its 0.5 crossing is the midpoint `m` of the
two sample times that bracket the edge. klt's `step_resolution` returns the
largest sample gap `g` overlapping the 1 fs either side of that midpoint.
The interval `[m − g/2, m + g/2]` therefore encloses the bracketing samples.
The grader checks that the two measurements have matching counts and each
analog crossing lies in its corresponding interval.

For a launch, the sampling upper bound is the largest upper endpoint minus
the smallest lower endpoint among the changing gates' final crossings.
Different gates or launches can limit the interpolated skew and this bound.
The transition and point CSVs identify both. This bound covers interpolation
within the observed sample brackets. Sensitivity of the simulated trajectory
to the integration step is a separate quantity measured by a finer-step replay.

A measured skew above 100 ps is a failure. A point passes when all four
fleet walks cover the required changes, the decoder, gate and worker-hash
checks pass, and every sampling upper bound is at most 100 ps. A nominally
in-limit result with a bound above the limit is unresolved. Missing
measurements, mismatched brackets and local debug reports also leave a point
in error. The record includes all 45 rows and exits nonzero for failures or
errors.

Each report at `out/<name>/report.json` has a matching `<name>.request.json`.
For a retry over a disjoint subset of successful points, name the request and
its output directory `<walk>__<suffix>`, keeping `<walk>.spice` in its
`netlist` field. The record checks the worker SHA-256 against the archived bytes
for each report and each batch shard that produced a passing result. It also
checks klt's request identity against the archived measurement definition.
At collection, `record` renders all four walk decks again from a temporary
clean checkout of the commit being qualified, using the local PDK and
toolchain. Each submitted deck must match that render byte for byte before
the writer creates a record. A mismatch identifies the walk, commit and
digests. Collect from the matching design revision or rerun the changed
walks. The archive's `provenance.json` stores the full design commit.

The worker that produced each passing result must also report the pinned
`cornerMOSlv.lib` SHA-256 as the library it executed, with a matching
comparison. That hash does not cover the files the library includes, so the
same receipt must also report `runner_model_library_closure` for the corner's
process section with exactly the pinned dependency digests in `run.py`. The
worker's klt must be new enough to report it; klt 0.10.9 does not, and its
points stay incomplete. The request's transient must also run from zero to the
end of the walk's final clock period.

## Replay

Use the [pinned PDK](../README.md#install-the-pinned-models) with
`libs.tech/xschem` and `libs.ref/sg13g2_stdcell/spice` also checked out.
Rendering and recording here used xschem 3.4.7, klt
`0.10.18.dev78+g7c8d7fcc4d45` and ngspice 47 with OSDI. From the repository root with
`PDK_ROOT` set, render and run the batch grid.

```sh
python3 -m sim.clock_skew.run render sim/clock_skew/_build/run
klt sim --batch-set sim/clock_skew/_build/run/*.request.json \
  -o sim/clock_skew/_build/run/out --wait-for-capacity 600
python3 -m sim.clock_skew.run record sim/clock_skew/_build/run
```

Each walk at each PVT point is one fleet job, limited to 3600 s. A full walk has not yet
been run on the fleet. A 55 ns probe at mos_ss, 27 °C, 1.08 V took 74.7 s there (job
`klt-sim-2ce5e464759b97d5a96f7626542a`). Linear scaling puts the longest walk (1265 ns)
near 1700 s; that is an estimate. The same probe's worker ran klt 0.10.9, so the grid
cannot qualify until the fleet image reports model dependencies. A batch submission that
fails is reported; do not run the grid on the submitting host instead.

To debug one corner, copy a request, keep one process, temperature and rail,
and run it with `--backend local`. Such a run does not qualify the grid.

```sh
python3 -m unittest sim.tests.test_clock_skew
```
