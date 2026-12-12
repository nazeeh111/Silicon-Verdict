// At t=9 check the 7th capture following one synchronous reset and six loads.
// A symbolic control value includes every alias, with the only injection at 0xff.
module phase_proof(input clk, input [31:0] raw, input [7:0] code,
                   input [7:0] data, input [3:0] addr, output mismatch);
    reg [3:0] t=0;
    reg [31:0] v;
    reg injected;
    always @(posedge clk) begin
        t<=t+1;
        if(t==0) v<=raw;
        if(t==7) injected<=code==8'hff && data[0];
    end
    wire [7:0] a0=v[7:0], b0=v[15:8], a1=v[23:16], b1=v[31:24];
    wire [7:0] ui=t==1?a0:t==2?b0:t==3?a1:t==4?b1:data;
    wire [7:0] cmd=t<5?{t[2:0],5'b0}:t<7?8'hb0:t==7?code:{4'b0,addr};
    wire [7:0] a=injected?a1:a0,b=injected?b1:b0;
    wire [7:0] y,oe,dout;
    tt_um_silicon_verdict project(.clk(clk),.ena(1'b1),.rst_n(t!=0),.ui_in(ui),
          .uio_in(cmd),.uo_out(y),.uio_out(dout),.uio_oe(oe));
    wire [7:0] expected = addr==15 ? 8'd7 : addr==0 ? a :
        addr==1 || addr==14 ? a^b : addr<8 ? a+b : 8'd3*a+8'd5*b;
    assign mismatch=t!=8 || oe!=0 || dout!=0 || y!=expected;
endmodule
