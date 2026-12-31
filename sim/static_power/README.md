# Held-endpoint bias and leakage fixture

This harness solves both settled full-scale endpoints at every PVT/reference
point and estimates mapped-decoder leakage. Results live in dated files under
`records/`; a rerun adds a record and says why it supersedes the earlier one.
Latest: [20261231-055419-886bc65](records/20261231-055419-886bc65.md).

The [DC fixture](endpoint.spice.in) is driven by [run.py](run.py), the
[one-cell cross-check](crosscheck.py) instantiates all 1,023 cells, and
[decoder.py](decoder.py) maps the RTL and sums Liberty leakage.

## Endpoint table fields

| CSV fields | Meaning and accounting |
|---|---|
| `p_v`, `m_v`, `vbias_v`, `vcas_v` | Settled pin and bias voltages in V. VCAS is the IREF pin voltage. |
| `p_a`, `m_a`, `pullups_mw`, `deselected_pullup_mw` | Currents in A from VDD through the two loads into the array. VDD × (I_P + I_M) includes both resistors and the cell paths. The deselected share is VDD × I_M for P selection and VDD × I_P for M selection. It stays entirely in the pull-up row. |
| `receiver_a`, `follower_gate_a`, `array_vcas_a` | Three signed currents from IREF into the receiver stack, follower gate and array cascode gates. The fixture splits the original common node with zero-volt meters and checks that these currents sum to the applied IREF. |
| `reference_mw`, `receiver_mw` | Charge VCAS × IREF once to the reference allowance. VCAS × receiver current is the receiver's share of that pin power. A negative cascode-gate current returns charge to IREF. Upstream reference generation is outside the boundary. |
| `follower_a`, `array_vbias_a`, `follower_mw` | `follower_a` meters the whole bias network's VDD branch, which includes the tail and signed VBIAS gate load. VDD × follower current enters the local allowance once. |
| `gp_a`, `gm_a`, `switch_gate_mw` | Signed currents delivered by the ideal gate drivers to all P and M switch gates. The high gate bank draws power at VDD, the low bank at 0 V. |
| `local_mw`, `local_headroom_mw`, `reference_headroom_mw` | Local = follower + switch gate + decoder, all in mW. Headroom is the respective allowance minus its modeled draw. |

## Reproduction

Follow the [model and compiler setup](../README.md#install-the-pinned-models)
and put `yosys` and `yosys-abc` on PATH. From the project root, use fresh
output paths. The second command regenerates the endpoint tables and mapped
netlist and prints the limiting cases. The third runs the explicit array.

```sh
git -C "$PDK_ROOT" sparse-checkout add ihp-sg13g2/libs.ref/sg13g2_stdcell/lib \
  ihp-sg13g2/libs.ref/sg13g2_stdcell/verilog
python3 -m sim.static_power.run sim/static_power/_build/replay
python3 -m sim.static_power.crosscheck sim/static_power/_build/replay/crosscheck.csv
diff -ru sim/static_power/records/20261231-055419-886bc65 sim/static_power/_build/replay
python3 -m unittest discover -s sim/tests
```

Then run the [decoder regression](../../verification/README.md) on the mapped
netlist with the PDK functional cell models, inside its virtual environment.

```sh
V="$PDK_ROOT/$PDK/libs.ref/sg13g2_stdcell/verilog"
make -C verification SIM_BUILD="$PWD/sim/static_power/_build/gates" COMPILE_ARGS=-DFUNCTIONAL \
  VERILOG_SOURCES="$PWD/sim/static_power/_build/replay/decoder_mapped.v $V/sg13g2_stdcell.v $V/sg13g2_udp.v"
```
