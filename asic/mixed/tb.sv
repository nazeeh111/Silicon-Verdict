`timescale 1ns/1ps
`default_nettype none

module tb;
    localparam SWAPPED=SWAP_VALUE;
    reg clk=0, rst_n=0, ena=1;
    reg [7:0] ui=0, uio=0;
    wire [7:0] answer, dout, oe;
    integer n,i,j,g,tests=0,checks=0,guards=0;
    reg testing=0;
    tt_um_silicon_verdict dut(.ui_in(ui),.uio_in(uio),.clk(clk),.rst_n(rst_n),
        .ena(ena),.uo_out(answer),.uio_out(dout),.uio_oe(oe));

    reg [15:0] words[0:3];
    reg [7:0] q[0:3];
    reg [15:0] mask;
    reg [7:0] count, ctrl;
    function automatic [15:0] mul(input [15:0] x);
        mul=x[15:8]*x[7:0];
    endfunction

    task automatic cycle(input [7:0] opcode,input [7:0] value);
        begin uio=opcode;ui=value;#40;clk=1;#40;clk=0;#40;end
    endtask
    always @(ui or uio or rst_n or ena) if(testing) $fatal(1,"changed burst input");

    task automatic check(input [3:0] addr,input [7:0] want);
        begin
            uio={4'b0,addr};#60;
            if(answer!==want || dout!==0 || oe!==0)
                $fatal(1,"trial %d address %h got %h expected %h",tests,addr,answer,want);
            checks=checks+1;
        end
    endtask

    task automatic scan;
        integer k;
        begin
            check(15,count);
            for(k=0;k<4;k=k+1) begin
                check(2*k,words[k][7:0]);check(2*k+1,words[k][15:8]);check(8+k,q[k]);
            end
            check(12,mask[7:0]);check(13,mask[15:8]);check(14,ctrl);
        end
    endtask

    task automatic trial(input [15:0] u,v,input [7:0] a,b,
                         input integer clocks,input [3:0] active,input individual);
        integer k,p,sel,received;
        begin
            tests=tests+1;
            rst_n=0;cycle(0,0);rst_n=1;
            cycle(8'h40,u[7:0]^($test$plusargs("bad_input")?1:0));
            cycle(8'h41,u[15:8]);cycle(8'h50,b);
            for(k=0;k<4;k=k+1) begin
                words[k]=u;q[k]=b;
                if(individual) begin
                    words[k]=u^(16'hba51*(k+1));q[k]=b^(8'h3d*(k+1));
                    cycle(8'h10+2*k,words[k][7:0]);cycle(8'h11+2*k,words[k][15:8]);
                    cycle(8'h18+k,q[k]);
                end
            end
            mask=mul(u)^v;
            cycle(8'h1c,mask[7:0]^($test$plusargs("bad_mask")?1:0));
            cycle(8'h1d,mask[15:8]);cycle(8'h1e,0);cycle(8'h30,0);
            count=8'ha0; ctrl=0; scan();scan();
            received=clocks;
            if(clocks==2 && $test$plusargs("extra")) received=3;
            if(clocks==2 && $test$plusargs("missing")) received=1;
            if($test$plusargs("unarmed")) cycle(8'h1f,0);
            uio={4'h2,active};
            if(clocks==1 && $test$plusargs("wrong_product")) uio[0]=~uio[0];
            if(clocks==1 && $test$plusargs("wrong_filter")) uio[2]=~uio[2];
            ui=a;#60;testing=1;
            repeat(received) begin clk=1;#40;clk=0;#40;end
            testing=0;
            for(p=0;p<clocks;p=p+1) begin
                for(k=0;k<4;k=k+1) begin
                    sel=((k==0 || k==3) ? 0:1)^SWAPPED;
                    if(active[sel]) begin
                        words[k]=mul(words[k])^mask;
                        if(!individual && p==0 && words[k]!==v) $fatal(1,"unreachable stimulus");
                    end
                    if(active[2+sel]) q[k]=37*a+45*q[k];
                end
                ctrl={(ctrl[7:4]^{1'b1,a[6:4]}),a[3:0]};
            end
            case(clocks)
                0: count=8'ha0;
                1: count=8'ha1;
                2: count=8'ha3;
                default: count=8'ha7;
            endcase
            scan();
            if($test$plusargs("bad_read")) q[1]=q[1]^8'h80;
            scan();
        end
    endtask

    task automatic guard(input [7:0] a,b);
        begin
            uio=a;#60;
            if(answer!==b || dout!==0 || oe!==0) $fatal(1,"guard %d",guards);
            guards=guards+1;
        end
    endtask

    initial begin
        if(!$value$plusargs("n=%d",n)) n=256;
        if(n<0 || n>65536) $fatal(1,"sample size");
        ena=0;cycle(8'h40,1);guard(15,0);
        ena=1;rst_n=1;guard(15,8'ha0);guard(0,0);
        cycle(8'h10,8'ha5);guard(0,8'ha5);guard(15,8'ha8);
        ena=0;cycle(8'h10,1);guard(0,0);
        ena=1;guard(0,8'ha5);
        for(i=6;i<16;i=i+1) begin cycle(i*16,8'hff);guard(0,8'ha5);end
        cycle(8'h1f,8'h55);guard(15,8'ha8);
        for(g=0;g<16;g=g+1) begin
            for(j=0;j<4;j=j+1) begin
FROZEN_CALLS
            end
            trial(16'h1234,16'h9234,8'h23,8'h73,2,g[3:0],1);
        end
        for(i=0;i<n;i=i+1)
            trial(i,(i*9817+33823)&65535,i[7:0],i[15:8],2,4'hf,0);
        if(checks!==64*(n+592)||tests!==n+592||guards!==18) $fatal(1,"incorrect count");
        $display("PASS trials=%0d checks=%0d guards=%0d",tests,checks,guards);
        $finish;
    end
endmodule
`default_nettype wire
