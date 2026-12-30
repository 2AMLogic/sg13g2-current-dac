# Registered 10-bit thermometer decoder

`thermometer_decoder` accepts one unsigned 10-bit `code` at each rising edge
of `clk`. The 63-bit `unary` and 4-bit `binary` outputs have one register
stage. Both show the code presented before that edge as soon as the edge's
register updates settle, and hold it until the next rising edge.

For `n = code[9:4]`, bit `unary[i]` is asserted exactly when `i < n`. Bit 0
drives the first unary cell, bit 62 the last. `binary[3:0]` captures
`code[3:0]` in order, with weights 8, 4, 2 and 1 LSB. For example, the
transition from 15 to 16 changes the output pair from (0, 15) to (1, 0)
on the same edge. Full scale enables all 63 unary cells and all four binary
weights.

The module has no reset. Outputs are unspecified until the first rising edge
with a valid input. Drive zero for that edge when startup requires all cells
off. Run the [exhaustive cocotb regression](../verification/README.md) to check
the interface.
