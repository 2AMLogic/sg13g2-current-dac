// Bit 0 steers the first unary cell. All enables capture the same sample.
module thermometer_decoder (
    input  wire        clk,
    input  wire  [9:0] code,
    output reg  [62:0] unary,
    output reg   [3:0] binary
);
    integer i;
    always @(posedge clk) begin
        for (i = 0; i < 63; i = i + 1)
            unary[i] <= code[9:4] > i[5:0];
        binary <= code[3:0];
    end
endmodule
