# Clock-to-gate skew bench (pre-layout)

Transistor-level transient from the macro `clk` and `code[9:0]` pins to every
switch gate, against the 100 ps limit in
[target spec §1](../../spec/target-spec.md#1-pins-clock-and-qualification-corners).
Results are dated files under `records/`.
Latest: [20270101-004027-5c1fe88](records/20270101-004027-5c1fe88.md), 45 of 45 points pass, largest skew 35.3 ps.

## Circuit

[bench.py](bench.py) composes, in one netlist:

- [clk_buffer](../../design/clk_buffer.sch) and one
  [switch_driver](../../design/switch_driver.sch) per simulated group,
  netlisted with `klt netlist`;
- the mapped decoder of the
  [static power record](../static_power/records/20261231-055419-886bc65/decoder_mapped.v),
  with the PDK's transistor netlists of its cells;
- the [unit cell](../../design/lsb_cell.sch) devices as sinks and gate loads,
  the [bias network](../../design/bias_network.sch) fed 31.2805 µA, and
  50 Ω / 1 pF on P and M.

Cells, drivers, sinks and bias share the MOS section, temperature and rail.
Mismatch is off. Interconnect and supplies are ideal.

## Stimulus

10 ns period, 50% duty, 100 ps edges. Each code is valid from 1 ns before its
sampling edge to 0.3 ns after it (50% points). For the rest of the cycle the
pins carry its complement, so a setup or hold failure shows up as a wrong gate.
The old code of each transition is the previous sample. With the
[driver's retiming stage](../../design/README.md#clock-buffer-and-switch-driver)
the launching edge is the one after the edge that sampled the new code.

## Coverage of the 368 changes

One code walk runs at every PVT point. It holds 0 ↔ 1023, the carries into
unary group 1, 32 and 63 in both directions (15↔16, 511↔512, 1007↔1008), all
240 ordered low-nibble changes at codes 496–511, and the connecting changes.

That measures 248 of the 368 changes directly. The other 120 are the carries
into the remaining 60 unary groups, covered by the §1 bounding method:

- every unary group is the same flip-flop, driver and sink on the same CK,
  supply, bias and output nodes;
- pre-layout, gate nets have no coupling to one another, so a change is
  characterized by the direction of each binary bit and the number of unary
  groups rising and falling;
- each uncovered carry is in the class of a measured carry. Its bound is the
  latest minus the earliest crossing over all measured changes of that class.

A carry differs from its measured representative in how many other unary
groups are on, which sets the DC level at P and M. The three representatives
sit at the bottom, middle and top of that range. Nothing is claimed for legal
changes outside the 368, and extraction reopens the argument, because routed
gate nets will couple.

## Reductions

1. **Merged groups.** Over the walk, groups with identical enable sequences
   have identical nodes. They are simulated once, with flip-flop, driver and
   sink multiplicity equal to the number of groups. Unit loads still total
   1,023 and the CK load is that of all 67 flip-flops and drivers. The
   multiplied flip-flop reads an ideal copy of its D net.
2. **Decoder cone.** Only the mapped cells feeding the simulated flip-flops
   are included. Because this removes fanout from the logic,
   [decoder.py](decoder.py) separately runs every combinational cell over all
   368 changes at all 45 points and measures the code-to-D delay.

[check.py](check.py) compares a merged run with one that instantiates unary
groups 0, 1 and 62 and the other 60 separately, and a 100 ps maximum timestep
with 10 ps, at ss / −40 °C / 1.08 V. Its results are kept with each record.

## Grading

[run.py](run.py) checks every crossing of every simulated gate against the
expected logic. A missing, extra or wrong-direction crossing makes the point
ERROR; a skew or class bound above 100 ps makes it FAIL.

## Replay

Needs the [pinned PDK](../README.md#install-the-pinned-models) including
`libs.ref/sg13g2_stdcell/spice`, `xschem`, and `klt` with the batch fleet.
From the repository root, with `PDK_ROOT` set:

```sh
python3 -m sim.clock_skew.run render sim/clock_skew/_build/run
klt sim --batch-set sim/clock_skew/_build/run/*.request.json \
  -o sim/clock_skew/_build/run/out --wait-for-capacity 600
python3 -m sim.clock_skew.run record sim/clock_skew/_build/run
python3 -m unittest sim.tests.test_clock_skew
```
