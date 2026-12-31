# Reference receiver and bias network

This fixture characterizes [bias_network.sch](../../design/bias_network.sch)
driving the [LSB cell](../../design/lsb_cell.sch), using the circuit-generated
VBIAS and VCAS in every measurement. The
[unit-cell fixture](../unit-cell/README.md) is the fixed-bias comparison.

Record: [20261231-040434-cb73ce5](records/20261231-040434-cb73ce5.md).

| Result over the 135 cases | Value |
|---|---|
| Rail current vs `Iref`/16 | −0.17% to +0.98%, no ±6% allocation misses |
| Rail current vs fixed bias | −0.093% to +0.063% |
| Minimum incremental resistance | 305.99 MΩ |
| Shared σ/mean from the bias network | 0.087% to 0.136% |
| Minimum phase margin | 27.6° (200 pF on IREF) |
| Footprint vs the 23,760 µm² reserved | 4,277 µm² short with end dummies, 475 µm² spare without |

## Reproduce from a clean checkout

Install the [pinned model cards, OSDI compiler and ngspice](../README.md#install-the-pinned-models),
then extend the sparse checkout for the xschem symbols. Put `xschem` and
`klt` (version 0.10.9 used for the record) on PATH. From the repository root:

```sh
git -C "$PDK_ROOT" sparse-checkout add ihp-sg13g2/libs.tech/xschem
python3 sim/bias-network/run.py                             # batch fleet
python3 sim/bias-network/run.py --backend local-parallel    # without the fleet
```

The runner netlists both schematics with `klt netlist`, writes 405 decks to a
fresh workspace under `_build/`, runs them as one `klt sim` deck list, checks
every unit and writes a record. It checks both ngspice output streams for
errors and ignored commands and saves both streams in the record bundle.
It exits nonzero on a failed verdict or missing or invalid measurements.
`--record-only <workspace>` records a finished run again without simulating.

## Experiments

135 cases: `mos_{tt,ss,ff,sf,fs}` × −40, 27, 125 °C × 1.08, 1.20, 1.32 V ×
30.65489, 31.28050, 31.90611 µA reference. Each case has three decks.

- **DC.** Solve the network and cell with both pins at the rail for each
  selection. Then, for each selection, step both pins independently from the
  rail to rail − 150 mV in 5 mV steps and linearize with
  `tf i(Vsel) Vsel`. The signed errors are against `Iref`/16 and against the
  selected current at the same condition in the
  [fixed-bias record](../unit-cell/records/20261230-213129-ad6a2af.md). The
  runner requires the exported cell to match that record's netlist.
- **Shared mismatch.** Load `mos_<corner>_mismatch`. The bias-network devices
  vary; the observed cell is a copy with `mm_ok=0` on all four devices.
  Seed = 20261231 + case index (grid order above). Each of 1,000 resets draws
  one network realization, held through P at the rail, P at 150 mV drop, M at
  the rail and M at 150 mV drop, with the opposite pin at the rail. The deck
  expands MSRC into 144 source instances and MCAS into 16 cascode instances
  at `m=1`. The PDK draws width and length per instance and scales threshold
  and mobility variation by gate area. The follower and multifinger tail
  retain their schematic sizing.
- **Loop gain.** Break the loop at the follower gate, load VBIAS and VCAS with
  the gates of 1,023 units and sweep with 2, 20, 200 and 1,000 pF on IREF.
  The estimate clamps the array source and cascode drain voltages. The same
  deck reads signed gate leakage with positive current flowing into the array.

For the joint array study ([target spec §3](../../spec/target-spec.md#3-static-yield-experiment))
`draws.csv.gz` pairs each draw's VBIAS, VCAS and unit current across both
selections. The array study still has to sample the units together with the
network.
