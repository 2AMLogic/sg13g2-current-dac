# SG13G2 simulation

The smoke fixture biases two identical diode-connected `sg13_lv_nmos`
devices at half the fixture supply, and two identical `rppd` resistors at
the full supply. Separate voltage sources measure all four branch currents.
The nominal **fixture supply is 1.20 V**. The DAC analog rail is a separate
design decision in [DR-0001](../spec/decision-records/DR-0001-supply-and-unit-cell.md).

## Install the pinned models

Run these commands from the repository root in Bash on x86-64 Linux with
Git, curl, tar, Python 3.11+ and a C/C++ build toolchain. They install in
the ignored `sim/build/` directory. The recipes use ngspice 47 with OSDI and
OpenVAF-Reloaded v24.0.3mob.

```sh
set -e
build_dir="$PWD/sim/build"
mkdir -p "$build_dir"
export PDK_ROOT="$build_dir/IHP-Open-PDK"
export PDK=ihp-sg13g2
git clone --depth 1 --branch v0.3.0 --filter=blob:none --sparse \
  https://github.com/IHP-GmbH/IHP-Open-PDK.git "$PDK_ROOT"
git -C "$PDK_ROOT" sparse-checkout set ihp-sg13g2/libs.tech/ngspice ihp-sg13g2/libs.tech/verilog-a
test "$(git -C "$PDK_ROOT" rev-parse HEAD)" = 5cccb161f7492697cfa52eb14dc03beb00bdca9e

compiler=openvaf-r-v24.0.3mob-linux-x86_64
curl -fLsS "https://github.com/OpenVAF/OpenVAF-Reloaded/releases/download/v24.0.3mob/$compiler.tar.gz" \
  -o "$build_dir/$compiler.tar.gz"
(cd "$build_dir" && echo "4567e391cbfb5b133a88106f412cb8c296074ed3d68e9a2e29469e064a91ac8f  $compiler.tar.gz" | sha256sum -c - && tar xf "$compiler.tar.gz")
export PATH="$build_dir/$compiler/bin:$PATH"
(cd "$PDK_ROOT/$PDK/libs.tech/verilog-a" && bash -e openvaf-compile-va.sh --compile-model-generic)
python3 -c 'from sim.harness.pdk import find_pdk; print(find_pdk().version)'
```

The last command should print `0.3.0`. Keep the PDK's Git metadata. The
harness reads the exact release tag at HEAD and flags tracked edits with
`-dirty`. An unknown or different revision fails preflight before even the
ngspice version probe. Decks preload the compiled PSP103, PSP103 NQS and
R3-CMC modules from the selected installation. The simulator skips user
startup files for these decks.

If ngspice 47 is already on PATH with OSDI support, proceed to the runs.
To build the recorded version from a release tarball, install GNU Make, GCC,
G++, Bison and Flex, then run

```sh
(cd "$build_dir" &&
  curl -fLsS https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/47/ngspice-47.tar.gz -o ngspice-47.tar.gz &&
  echo "894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f  ngspice-47.tar.gz" | sha256sum -c - &&
  tar xf ngspice-47.tar.gz &&
  cd ngspice-47 &&
  ./configure --prefix="$build_dir/ngspice" --without-x --with-readline=no &&
  make -j4 && make install)
export PATH="$build_dir/ngspice/bin:$PATH"
ngspice --version
```

In a new shell, restore `PDK_ROOT` and the ngspice binary directory on
`PATH`. The default variant is `ihp-sg13g2`.

## Run the fixture

```sh
python3 -m sim.harness.cli list
python3 -m sim.harness.cli run sim/smoke --corners tt --subset-reason "Typical-process model-loading smoke"
python3 -m sim.harness.cli run sim/mismatch --subset-reason "Local mismatch at nominal bias and temperature"
python3 -m sim.harness.cli selftest sim/smoke --jobs 4
```

- **Nominal smoke.** The typical-process record includes 27 °C and 1.20 V
  among its nine temperature/supply combinations. Each NMOS branch must
  carry at least 0.1 µA and each resistor branch at least 1 µA. Removing either
  device leaves its source measuring zero and fails that branch's check.
  At 27 °C and 1.20 V, each NMOS carried 35.0901 µA and each resistor
  454.6802 µA. [Smoke record](smoke/records/20261230-162221-ec0bbda.md) ·
  [nominal raw log](smoke/corners/20261230-162221-ec0bbda/tt_27c_1.20v.log).
- **Local mismatch.** The second run selects `mos_tt_mismatch` and
  `res_typ_mismatch` at 27 °C and 1.20 V. It sets the random seed before the
  first reset, reloads the model parameters for each operating point, and
  records 32 draws of each pair's branch-current difference. The sample
  standard deviation (N − 1 denominator) must be at least 1 pA for each
  pair. With seed 2026 the NMOS difference had σ = 2.34886 µA and the
  resistor difference had σ = 3.70687 µA. [Mismatch record](mismatch/records/20261230-162249-2eaf678.md) ·
  [raw draws](mismatch/corners/20261230-162249-2eaf678/tt_mismatch_27c_1.20v.log).
- **Process control.** `selftest` runs five MOS corners at −40, 27 and
  125 °C and 1.08, 1.20 and 1.32 V, with resistors typical throughout.
  It repeats all 45 labelled points with every MOS section forced to typical.
  It checks point identity, measurement completeness and collapse of
  process sensitivity. Each invocation prints its scratch directory and
  maximum process spread by observable. See the [negative-control result](smoke/selftest.md).

Each `run` writes an append-only record, a frozen manifest and circuit,
composed decks and raw logs under its experiment directory. Add
`--no-write` for a disposable run. The [harness guide](harness/README.md)
describes the evidence format.

## Sized LSB current cell

The [unit-cell fixture and record](unit-cell/README.md) cover the two-pin
compliance sweep and the source-only and complete-cell local mismatch
experiments on the reusable xschem schematic.

## DR-0001 supply probes

The LV/HV comparison behind
[DR-0001](../spec/decision-records/DR-0001-supply-and-unit-cell.md):
270 DC decks (31 output voltages each) and 180 transient decks. After the
installation above, with `openvaf-r` still on `PATH` and `PDK_ROOT` set, run
from the repository root. `klt` must be installed with access to the batch
fleet.

```sh
run="$PWD/sim/supply_probe/_build/run"   # must not exist yet
python3 -m sim.supply_probe.probe render "$run"
klt sim "$run/request.json" -o "$run/out" --report-out "$run/report.json" \
  --wait-for-capacity 600 --format json
python3 -m sim.supply_probe.probe record "$run"
```

Without the fleet, add `--backend local-parallel` to the `klt sim` command.

`render` checks the PDK release and the compiler binary, writes one deck per
case, and copies the model cards and locally compiled OSDI objects beside them,
so the runner executes those files. `record` requires exactly one complete
result per requested case and exits 1 otherwise, after writing an `error`
record. [Recorded run](supply_probe/records/20261230-203242-27ad8dd.md).
