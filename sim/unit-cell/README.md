# LSB cell compliance and local mismatch

This fixture characterizes one [xschem unit cell](../../design/lsb_cell.sch)
at fixed replica biases for the impedance and spread rows of the
[target specification, §§2–3](../../spec/target-spec.md). The DC data
include the current at the deselected pin.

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

The integrated array study must account for its shared bias network,
both loaded outputs and spatial gradients when scoring all 1,024 codes.
These measurements supply the unit-level DC and local-variation inputs.
