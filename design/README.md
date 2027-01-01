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

## Reference receiver and bias network

[bias_network.sym](bias_network.sym) instantiates the
[receiver](bias_network.sch). It takes the 31.2805 µA reference, sourced
**into** the IREF pin, and drives the cell's VBIAS and VCAS. All devices are
`sg13_lv_nmos` with bulk at VSS. There are no resistors or capacitors.

| Device | W × L (µm) | m / fingers | Connection and function |
|---|---|---|---|
| MSRC | 10 × 10 | m = 144 | Gate VBIAS, source VSS: 16 units of the cell's source |
| MCAS | 2 × 1 | m = 16 | Gate and drain on IREF: 16 units of the cell's cascode |
| MFOL | 2 × 2 | 1 | Source follower: gate IREF, drain VDD, source VBIAS |
| MTAIL | 144 × 1 | 16 fingers | Diode on VBIAS: follower tail |

**The IREF node is VCAS.** Wire the cell's VCAS to IREF and its VBIAS to
VBIAS. The diode-connected cascode sets VCAS. The follower sets VBIAS so
that the 16-unit source carries exactly the reference current. The receiver's
cascode and each cell's cascode share VCAS, so their sources sit at nearly
the same drain voltage and the ratio is 16:1. The follower is needed because
VBIAS (down to about 40 mV at fast/hot) is below the source drain voltage,
so the source cannot be diode connected. Its supply current and the array's
VBIAS gate leakage do not come out of the reference.

The reference source must comply up to the VCAS voltage. Capacitance on IREF
affects the loop's phase margin. See the
[characterization record](../sim/bias-network/records/20261231-044259-97a77d6.md) for the
measured range, the margins and the footprint estimate.

## Clock buffer and switch driver

[clk_buffer](clk_buffer.sym) ([schematic](clk_buffer.sch)) and
[switch_driver](switch_driver.sym) ([schematic](switch_driver.sch)) use
`sg13_lv` devices only, L = 0.13 µm, on the common 1.2 V rail.

| Block | Pin | Dir | Function |
|---|---|---|---|
| clk_buffer | CLK | in | Macro clock |
| clk_buffer | CK | out | Non-inverting internal clock for the decoder flip-flops and every driver |
| switch_driver | EN | in | One group enable from the decoder (`unary[i]` or `binary[i]`), active high |
| switch_driver | CK | in | The same CK net |
| switch_driver | GP | out | Follows EN. High steers the group to P |
| switch_driver | GM | out | Complement of EN. High steers the group to M |
| both | VDD, VSS | — | Common rail and ground. Gates swing rail to rail |

One driver per group (67 in all) drives both gate nets of its 1, 2, 4, 8 or
16 unit cells. All groups use the same driver, with no dummy loads on the
binary groups.

**Latency.** The driver is a second, differential master-slave stage. It
samples EN on the rising edge of CK, while the decoder flip-flop that produced
EN takes its next value on that same edge. A code sampled at macro clock edge
n reaches the gates after edge n+1. The latency is one cycle longer than the
decoder's own register, and it is the same for every group. Gate timing then
depends on the clock, the driver and its load, and not on the decode path.

**Inside the driver.** Local inverters make CKN and CKP. EN and its complement
pass through transmission gates into a cross-coupled master (open while CK is
low), are buffered, and pass into a cross-coupled slave (open while CK is
high). Two inverters drive each output. Each final PMOS uses two parallel 7.5 µm
devices. The GP and GM paths after the input inverter use the same device
sizes. The measured skew includes rise and fall timing and the loads on P and M.

**Clock load.** The buffer is two inverters, sized so that CK follows CLK
within the 0.3 ns data hold at the slow corner; the binary data pins reach
their flip-flops with no logic to delay them. Its first stage presents 48 µm
of gate width to the CLK pin.

| Buffer stage | NMOS W × m (µm) | PMOS W × m (µm) |
|---|---|---|
| 1 | 8 × 3 | 8 × 3 |
| 2 | 8 × 8 | 10 × 24 |

The GP/GM crossing level, the drivers' power and their area have not been
characterized. [Skew bench and records](../sim/clock_skew/README.md).
