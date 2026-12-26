module counter (
    input wire clk,
    input wire rst,
    output reg [3:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 4'd0;
        else if (count != 4'd15)
            count <= count + 4'd1;
        // 教学反例：计数到 15 后保持原值，漏掉了回零。
    end
endmodule
