module counter (
    input wire clk,
    input wire rst,
    output reg [3:0] count
);
    // 教学反例：缺少 posedge rst，只能在时钟上升沿复位。
    always @(posedge clk) begin
        if (rst)
            count <= 4'd0;
        else
            count <= count + 4'd1;
    end
endmodule
