module counter (
    input wire clk,
    input wire rst,
    output reg [3:0] count
);
    // 显式计算下一状态，包括计满后回零。
    wire [3:0] next_count;
    assign next_count = (count == 4'd15) ? 4'd0 : count + 4'd1;

    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 4'd0;
        else
            count <= next_count;
    end
endmodule
