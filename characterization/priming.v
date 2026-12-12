// Non-vacuous terminal experiments at each acquisition boundary.
// Only the final observation switches the lane address. This keeps the
// launch command unchanged for the entire prefix being checked.
module prefix_check #(parameter integer STOP = 9)
  (input clk, input [31:0] operands, input [3:0] chosen, address,
   input broadcast, output mismatch);
  reg [3:0] phase = 0;
  reg [31:0] saved;
  reg [3:0] target;
  reg all_lanes;
  always @(posedge clk) begin
    phase <= phase + 1;
    if (phase==0) begin
      saved <= operands;
      target <= chosen;
      all_lanes <= broadcast;
    end
  end
  wire [7:0] a0=saved[7:0], b0=saved[15:8], a1=saved[23:16], b1=saved[31:24];
  wire [2:0] cmd = phase==STOP ? 0 : phase<=4 ? phase[2:0] : phase<=6 ? 5 : 6;
  wire [7:0] ui = phase==1 ? a0 : phase==2 ? b0 : phase==3 ? a1 : b1;
  wire [7:0] y,oe,dout;
  wire [7:0] ctl = {cmd, all_lanes, (phase==STOP ? address : target)};
  tt_um_silicon_verdict project(.clk(clk),.ena(1'b1),.rst_n(phase!=0),
      .ui_in(ui),.uo_out(y),.uio_in(ctl),.uio_oe(oe),.uio_out(dout));
  wire [7:0] a = STOP==9 ? a1 : a0, b=STOP==9 ? b1 : b0;
  wire [7:0] expected = address==15 ? STOP-1 :
    (!all_lanes && address!=target) ? 8'd0 :
    address==0 ? a : address==1 || address==14 ? a^b :
    address<8 ? a+b : 8'd3*a+8'd5*b;
  assign mismatch = phase!=STOP || oe!=0 || dout!=0 || y!=expected;
endmodule
