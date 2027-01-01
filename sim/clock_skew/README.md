# Clock-to-gate skew bench (pre-layout)

This transistor-level transient measures skew from the macro `clk` pin to all
switch gates against the 100 ps limit in [target spec §1](../../spec/target-spec.md#1-pins-clock-and-qualification-corners).
**The 100 ps limit is not yet verified over PVT.** No point of the current
bench has qualifying evidence. Dated results are under [records/](records/).
The [full-bench record](records/20270101-012534-d966743.md) holds the
incomplete grid and the spot checks. The [reduced-bench
record](records/20270101-004027-5c1fe88.md), with its 45 of 45 pass, is
[superseded](records/20270101-021000-223e0a0.md).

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

At each capture the grader checks every decoder D level against the expected
code at the buffered clock's rising 50% crossing. It reports the shortest
observed D-to-clock interval at that point. The gate check verifies the
registered result from every group on the following launch. Skew is the span
of the final 50%-rail crossings over all changing gates. Gate crossing times
are relative to the rising macro clock's 50%-rail crossing.

A point passes only when all four walks, their decoder and gate measurements,
and their netlist hashes reconcile. A measured skew above 100 ps is a failure.
Missing reports, unresolved measurements, wrong gate or data levels, and
netlist-hash mismatches leave the point in error. All 45 rows appear in the
record. The record command returns a nonzero status for failures or errors.

Each report at `out/<name>/report.json` has a matching `<name>.request.json`.
For a retry over a disjoint subset of successful points, name the request and
its output directory `<walk>__<suffix>`, keeping `<walk>.spice` in its
`netlist` field. The record checks the worker SHA-256 against the archived bytes
for each report and each batch shard that produced a passing result.

## Replay

Use the [pinned PDK](../README.md#install-the-pinned-models) with
`libs.tech/xschem` and `libs.ref/sg13g2_stdcell/spice` also checked out.
Rendering uses xschem and klt with `netlist --no-provenance-header`. The
simulator is ngspice 47 with OSDI. From the repository root with
`PDK_ROOT` set, render and run the batch grid.

```sh
python3 -m sim.clock_skew.run render sim/clock_skew/_build/run
klt sim --batch-set sim/clock_skew/_build/run/*.request.json \
  -o sim/clock_skew/_build/run/out --wait-for-capacity 600
python3 -m sim.clock_skew.run record sim/clock_skew/_build/run
```

Each PVT point is one fleet job, limited to 3600 s. A full walk has not yet
been shown to finish within that limit. A batch submission that fails is
reported; do not run the grid on the submitting host instead.

To debug one corner, copy a request, keep one process, temperature and rail,
and run it with `--backend local`. Such a run does not qualify the grid.

```sh
python3 -m unittest sim.tests.test_clock_skew
```
