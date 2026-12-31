# LSB cell compliance and local mismatch

This is the **fixed-bias comparison**: VBIAS and VCAS are solved from ideal
`Iref`/16 replicas and held. The circuit that generates them on the macro is
characterized separately in the
[bias-network record](../bias-network/records/20261231-040434-cb73ce5.md)
([fixture](../bias-network/README.md)).

This fixture characterizes one [xschem unit cell](../../design/lsb_cell.sch)
at fixed replica biases for the impedance and spread rows of the
[target specification, §§2–3](../../spec/target-spec.md). The DC data
include the current at the deselected pin.

The [qualification record](records/20261230-213129-ad6a2af.md) reports a
305.8479 MΩ minimum incremental resistance and 0.46395% worst source σ/mean
for 900 µm² of drawn source gate. The largest complete-cell σ/mean is
0.47795%. As a cross-check, the smallest adjacent 5 mV I–V secant is
306.7500 MΩ. Across the grid the secant conductance differs from the mean
small-signal conductance at its ends by at most 0.00836%. The record
includes the limiting conditions and links to all draws.

## Reproduce from a clean checkout

Install the [pinned model cards, OSDI compiler and ngspice](../README.md#install-the-pinned-models)
and put xschem on PATH (recorded with 3.4.7). Keep `PDK_ROOT` set to the
IHP v0.3.0 checkout. From the repository root, extend the sparse checkout
to include the xschem symbols and run the full grid.

```sh
git -C "$PDK_ROOT" sparse-checkout add ihp-sg13g2/libs.tech/xschem
python3 sim/unit-cell/run.py --jobs 8
```

The runner creates a fresh workspace under `sim/unit-cell/_build/`, netlists
the schematic there and prints the path to the completed record. The job
count controls parallelism. Seeds and the requested matrix are independent
of worker scheduling.

## Operating points and incremental resistance

At each of 45 PVT points, apply 30.65489, 31.28050 and 31.90611 µA reference.
An ideal 16:1 reference division supplies the target unit current. To find
VBIAS, sweep the gate of a nominal source replica at 200 mV drain voltage
and interpolate the crossing of the target current. For VCAS, use a
diode-connected nominal cascode replica with its source at 200 mV and bulk
at ground. Check both replica currents at the interpolated gate biases, then
hold both voltages fixed. The replica dimensions come from the exported
cell. This is the unit characterization boundary for the later bias-network
design.

For each steering selection, independently step **both pins** from the rail
down to rail − 150 mV in 5 mV steps. Record the selected and opposite pin
currents into the cell and the source drain voltage at every operating point.
Linearize there with ngspice `tf i(Vsel) Vsel`. The result is the current
into the pin voltage source per volt, so the cell resistance is its negative
reciprocal. A nonpositive resistance or unresolved slope fails. The two
31 × 31 sweeps per PVT/reference point yield 259,470 operating points.

## Local mismatch and array inputs

Use the nominal `mos_<corner>` sections for the biases and DC grid, then
load the corresponding `mos_<corner>_mismatch` section. Each draw contains
one full cell and one isolated copy of MSRC. The isolated device has its
source and bulk at ground, the nominal VBIAS on its gate, and the exact
nominal full-cell source drain voltage for that selection and pin drop.
All four devices in the complete cell receive the PDK's local variation.

Set the recorded seed once per PVT/reference deck. Each of 1,000 resets
resamples the local model parameters. Within a draw, step the same devices
through P at the rail, P at 150 mV drop, M at the rail and M at 150 mV drop,
with the opposite pin always at the rail. The draw index thus pairs these
four operating points. The isolated source and the complete cell contain
distinct source instances. For each of the 540 conditions per experiment,
report the sample standard deviation (N − 1 denominator) and its percentage
of the mean.

## Evidence

Each record links the xschem netlist, rendered decks, logs and tool versions
to three data tables. `dc.csv.gz` identifies the selected pin and includes
both pin voltages, both currents, the source drain voltage and the local
incremental resistance. `draws.csv.gz` contains the isolated drain current
and both full-cell pin currents for every draw. `mismatch.csv` gives the
mean, sample standard deviation, σ/mean, seed and count for every condition
and experiment. Currents are in amperes. Reference columns are in µA.

To replay an individual archived deck after installing the pinned models,
unpack it with the recorded netlist and model paths. This example reproduces
the worst complete-cell mismatch condition.

```sh
bundle="$PWD/sim/unit-cell/corners/20261230-213129-ad6a2af"
mkdir -p sim/unit-cell/_build
replay="$(mktemp -d "$PWD/sim/unit-cell/_build/replay-XXXXXX")"
cp "$bundle/lsb_cell.spice" "$replay/"
tar -xzf "$bundle/decks.tar.gz" -C "$replay"
model_dir="$PDK_ROOT/ihp-sg13g2/libs.tech/ngspice"
ln -s "$model_dir/models" "$model_dir/osdi" "$replay/"
(cd "$replay/tt_-40c_1.08v_31.28050ua" && OMP_NUM_THREADS=1 ngspice -n -b mismatch.spice)
```

This run used OpenVAF-Reloaded v24.0.3mob with the generic CPU target.
The recorded PSP103 and PSP103 NQS object hashes also match the earlier
[supply probe](../supply_probe/records/20261230-203242-27ad8dd.md).

The integrated array study must account for its shared bias network,
both loaded outputs and spatial gradients when scoring all 1,024 codes.
These measurements supply the unit-level DC and local-variation inputs.
