`timescale 1ns/1ps
// Synchronous FIFO (single clock), power-of-two DEPTH.
// - Write accepted only when !full; read accepted only when !empty.
// - Overflow / underflow attempts are ignored and flagged for one cycle.
// - rdata is registered: it holds the popped word the cycle AFTER rd_en.
// - Simultaneous read+write is allowed when neither full nor empty.
//   If full, only the read happens; if empty, only the write happens.
module sync_fifo #(
    parameter DATA_WIDTH = 8,
    parameter DEPTH      = 16
) (
    input  wire                    clk,
    input  wire                    rst_n,      // synchronous, active low
    input  wire                    wr_en,
    input  wire [DATA_WIDTH-1:0]   wdata,
    input  wire                    rd_en,
    output reg  [DATA_WIDTH-1:0]   rdata,
    output wire                    full,
    output wire                    empty,
    output reg                     overflow,   // wr_en while full (1-cycle pulse)
    output reg                     underflow,  // rd_en while empty (1-cycle pulse)
    output wire [$clog2(DEPTH):0]  count
);
    localparam AW = $clog2(DEPTH);

    reg [DATA_WIDTH-1:0] mem [0:DEPTH-1];
    reg [AW-1:0]         wptr, rptr;
    reg [AW:0]           cnt;

    assign full  = (cnt == DEPTH);
    assign empty = (cnt == 0);
    assign count = cnt;

    wire do_wr = wr_en && !full;
    wire do_rd = rd_en && !empty;

    always @(posedge clk) begin
        if (!rst_n) begin
            wptr      <= {AW{1'b0}};
            rptr      <= {AW{1'b0}};
            cnt       <= {(AW+1){1'b0}};
            rdata     <= {DATA_WIDTH{1'b0}};
            overflow  <= 1'b0;
            underflow <= 1'b0;
        end else begin
            overflow  <= wr_en && full;
            underflow <= rd_en && empty;

            if (do_wr) begin
                mem[wptr] <= wdata;
                wptr      <= wptr + 1'b1;
            end
            if (do_rd) begin
                rdata <= mem[rptr];
                rptr  <= rptr + 1'b1;
            end

            case ({do_wr, do_rd})
                2'b10:   cnt <= cnt + 1'b1;
                2'b01:   cnt <= cnt - 1'b1;
                default: cnt <= cnt;
            endcase
        end
    end
endmodule
