`timescale 1ns/1ps
`default_nettype none
module tb;
    reg clk=0, rst_n=0, ena=1;
    reg [7:0] ui=0, uio=0;
    wire [7:0] y, dout, oe;
    integer k, n, i, handle, guards;
    reg [7:0] a,b;
    reg [LAST_TAP:0] output_bits;
    tt_um_silicon_verdict dut(.ui_in(ui),.uio_in(uio),.clk(clk),.rst_n(rst_n),
      .ena(ena),.uo_out(y),.uio_out(dout),.uio_oe(oe));
    wire [LAST_TAP:0] observed={
        TAP_LIST
    };

    task automatic pulse(input [7:0] op, input [7:0] arg);
        begin
            ui=arg; uio=op; #30 clk=1; #30 clk=0; #30;
        end
    endtask

    task automatic guard(input [7:0] op, input [7:0] want);
        begin
            uio=op; #40;
            if(y!==want || dout!==0 || oe!==0)
                $fatal(1,"bad word=%0d op=%0h want=%0d actual=%0d",k,op,want,y);
            guards=guards+1;
        end
    endtask

    initial begin
        if(!$value$plusargs("n=%d",n) || n<1 || n>65536) $fatal(1,"bad count");
        handle=$fopen("rows.bin","wb");
        if(!handle) $fatal(1,"cannot write trace");
        guards=0;
        for(k=0;k<n;k=k+1) begin
            a=k[7:0]; b=k[15:8];
            rst_n=0; pulse(0,0); rst_n=1;
            pulse(8'h1f,b);
            pulse(8'h30,a);
            uio=8'h2f; #40;
            $fdisplay(handle,"%b",observed);
            clk=1; #30; clk=0; #30;
            output_bits=observed;
            if($test$plusargs("flip") && k==1) output_bits[0]=~output_bits[0];
            $fdisplay(handle,"%b",output_bits);
            for(i=6;i<14;i=i+1) guard(i, a*21+b*25);
            guard(15,8'ha1);
        end
        $fclose(handle);
        $display("PASS %0d captures %0d guard reads",n,guards);
        $finish;
    end
endmodule
