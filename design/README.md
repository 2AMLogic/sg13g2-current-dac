# LSB current sink

Place [lsb_cell.sym](lsb_cell.sym) in xschem to instantiate the
[cascoded cell](lsb_cell.sch). All four devices are IHP `sg13_lv_nmos`.
Current enters P when GP is high and GM is low, and enters M with the
opposite drive. Drive the selected gate to the common rail and the other to
VSS. Tie VSS to analog ground. VBIAS drives the current-setting gate and
VCAS drives the cascode. The array supplies both replica biases externally
to this subcircuit.

| Device | W × L (µm) | Multiplicity | Function |
|---|---|---:|---|
| MSRC | 10 × 10 | 9 | Sets one unit of sink current |
| MCAS | 2 × 1 | 1 | Holds the source drain near its replica voltage |
| MSWP, MSWM | 1.2 × 0.25 each | 1 each | Steer the tail current to P or M |

The source occupies **900 µm² of drawn gate per LSB**. The ninth parallel
device gives margin over the 800 µm² source-area budget derived in
[DR-0001](../spec/decision-records/DR-0001-supply-and-unit-cell.md).
The cascode and steering devices retain the probe dimensions. The
[unit-cell fixture](../sim/unit-cell/README.md) netlists this schematic
directly and characterizes its compliance and local mismatch.
