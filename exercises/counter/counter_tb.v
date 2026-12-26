`timescale 1ns/1ps

module counter_tb;
    reg clk = 1'b0;
    reg rst = 1'b0;
    wire [3:0] count;

    counter dut (.clk(clk), .rst(rst), .count(count));

    always #5 clk = ~clk;

    task report_case;
        input [8*24-1:0] case_id;
        input [3:0] expected;
        begin
            $display("RESULT|%0s|%0d|%04b|%04b", case_id, $time, expected, count);
        end
    endtask

    initial begin
        #1 rst = 1'b1;
        @(posedge clk);
        #1 report_case("initial_reset", 4'd0);

        @(negedge clk);
        rst = 1'b0;
        @(posedge clk);
        #1 report_case("increment", 4'd1);

        // 在计数值为 1 时拉高复位，并在下一次上升沿之前检查。
        #1 rst = 1'b1;
        #1 report_case("async_reset", 4'd0);

        @(posedge clk);
        @(negedge clk);
        rst = 1'b0;
        repeat (15) @(posedge clk);
        #1 report_case("count_to_max", 4'd15);
        @(posedge clk);
        #1 report_case("wraparound", 4'd0);

        $finish;
    end
endmodule
