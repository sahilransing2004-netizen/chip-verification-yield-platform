`timescale 1ns/1ps
// Tiny demo for learning: DEPTH=4 so it fills quickly. Prints a table AND dumps a short waveform.
module demo_waves;
    reg clk = 0, rst_n = 0, wr_en = 0, rd_en = 0;
    reg [7:0] wdata = 0;
    wire [7:0] rdata;
    wire full, empty, overflow, underflow;
    wire [2:0] count;

    sync_fifo #(.DATA_WIDTH(8), .DEPTH(4)) dut (
        .clk(clk), .rst_n(rst_n), .wr_en(wr_en), .wdata(wdata), .rd_en(rd_en),
        .rdata(rdata), .full(full), .empty(empty), .overflow(overflow),
        .underflow(underflow), .count(count));

    always #5 clk = ~clk;          // 10 ns clock period

    task step(input w, input [7:0] d, input r, input [8*40-1:0] note);
        begin
            wr_en = w; wdata = d; rd_en = r;
            @(posedge clk); #1;      // let the DUT update after the edge
            $display("%t | wr=%b wdata=%3d | rd=%b | count=%0d full=%b empty=%b | rdata=%3d | ovf=%b unf=%b | %0s",
                     $time, w, d, r, count, full, empty, rdata, overflow, underflow, note);
        end
    endtask

    initial begin
        $timeformat(-9, 0, " ns", 8);
        $dumpfile("demo.vcd"); $dumpvars(0, demo_waves);
        $display("  time | inputs this cycle     |       | state AFTER the clock edge          | rdata | flags   | what we do");
        repeat (2) @(posedge clk);
        rst_n = 1;
        step(0, 0,   0, "idle after reset");
        step(1, 11,  0, "write 11");
        step(1, 22,  0, "write 22");
        step(1, 33,  0, "write 33");
        step(1, 44,  0, "write 44 -> now FULL");
        step(1, 55,  0, "write 55 while full (overflow)");
        step(0, 0,   1, "read (oldest = 11)");
        step(0, 0,   0, "idle: rdata shows 11");
        step(1, 66,  1, "write 66 + read 22 at the same time");
        step(0, 0,   1, "read 33");
        step(0, 0,   1, "read 44");
        step(0, 0,   1, "read 66 -> now EMPTY");
        step(0, 0,   1, "read while empty (underflow)");
        step(1, 77,  0, "write 77");
        step(0, 0,   1, "read 77");
        step(1, 88,  1, "write 88 + read while empty");
        $finish;
    end
endmodule