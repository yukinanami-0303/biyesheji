`timescale 1ns/1ps

module mux2_tb;
    reg a, b, sel;
    wire y;

    mux2 dut (.a(a), .b(b), .sel(sel), .y(y));

    task check;
        input [8*24-1:0] case_id;
        input a_value, b_value, sel_value, expected;
        begin
            a = a_value;
            b = b_value;
            sel = sel_value;
            #1 $display("RESULT|%0s|%0d|%b|%b", case_id, $time, expected, y);
        end
    endtask

    initial begin
        check("select_a_high", 1'b1, 1'b0, 1'b0, 1'b1);
        check("select_a_low",  1'b0, 1'b1, 1'b0, 1'b0);
        check("select_b_high", 1'b0, 1'b1, 1'b1, 1'b1);
        check("select_b_low",  1'b1, 1'b0, 1'b1, 1'b0);
        check("equal_low",     1'b0, 1'b0, 1'b1, 1'b0);
        check("equal_high",    1'b1, 1'b1, 1'b1, 1'b1);
        $finish;
    end
endmodule
