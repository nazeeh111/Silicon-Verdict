`timescale 1ns/1ps
`default_nettype none

module tb;
    reg clk=0, rst_n=0, ena=1;
    reg [7:0] ui=0, uio=0;
    wire [7:0] answer, dout, oe;
    integer n,i,j,tests=0,checks=0,guards=0;
    reg testing=0;
    tt_um_silicon_verdict dut(.ui_in(ui),.uio_in(uio),.clk(clk),.rst_n(rst_n),
        .ena(ena),.uo_out(answer),.uio_out(dout),.uio_oe(oe));

    function automatic [15:0] product(input [15:0] q);
        product=q[7:0]*q[15:8];
    endfunction

    task automatic cycle(input [7:0] command,input [7:0] value);
        begin
            uio=command;ui=value;#40;clk=1;#40;clk=0;#40;
        end
    endtask

    always @(ui or uio or rst_n or ena) if(testing)
        $fatal(1,"input changed in burst");

    reg [15:0] expected[0:5];
    reg [15:0] mask;
    reg [7:0] ctrl, count;
    task automatic check(input [3:0] a,input [7:0] want);
        begin
            uio={4'b0,a}; #60;
            if (answer!==want || dout!==0 || oe!==0)
                $fatal(1,"trial %d address %h got %h expected %h",tests,a,answer,want);
            checks=checks+1;
        end
    endtask
    task automatic scan;
        integer k;
        begin
            check(15,count);
            for (k=0;k<6;k=k+1) begin
                check(2*k,expected[k][7:0]);
                check(2*k+1,expected[k][15:8]);
            end
            check(12,mask[7:0]); check(13,mask[15:8]);
            check(14,ctrl);
        end
    endtask

    task automatic trial(input [15:0] a,b,input integer pulses,input individual);
        integer k,t,given;
        reg [15:0] initial_word;
        begin
            tests=tests+1;
            rst_n=0; cycle(0,0); rst_n=1;
            mask=product(a)^b;
            cycle(8'h40,a[7:0]^($test$plusargs("bad_input")?1:0));cycle(8'h41,a[15:8]);
            for(k=0;k<6;k=k+1) begin
                initial_word=individual ? a^(16'hba51*(k+1)) : a;
                expected[k]=initial_word;
                if(individual) begin
                    cycle(8'h10+2*k,initial_word[7:0]);
                    cycle(8'h11+2*k,initial_word[15:8]);
                end
            end
            cycle(8'h1c,mask[7:0]^($test$plusargs("bad_mask")?1:0));
            cycle(8'h1d,mask[15:8]); cycle(8'h1e,0); cycle(8'h30,255);
            ctrl=0;count=8'ha0;
            scan();scan();
            given=pulses;
            if (pulses==2 && $test$plusargs("extra")) given=3;
            if (pulses==2 && $test$plusargs("missing")) given=1;
            uio=8'h2f;ui=8'hff;#50;testing=1;
            repeat(given) begin clk=1; #40; clk=0; #40; end
            testing=0;
            for (t=0;t<pulses;t=t+1) begin
                for(k=0;k<6;k=k+1) begin
                    expected[k]=product(expected[k])^mask;
                    if(!individual && t==0 && expected[k]!==b)
                        $fatal(1,"unexpected reference launch");
                end
                ctrl={(ctrl[7:4]^4'hf),4'hf};
                count={count[7:3],count[1:0],1'b1};
            end
            scan();
            if($test$plusargs("bad_read")) expected[2]=expected[2]^16'h8000;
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
        ena=0; cycle(8'h40,1); guard(15,0);
        ena=1;rst_n=1;guard(15,8'ha0);
        cycle(8'h10,8'ha5); guard(0,8'ha5); guard(15,8'ha8);
        ena=0;cycle(8'h10,1);guard(0,0);
        ena=1;guard(0,8'ha5);
        for(i=5;i<16;i=i+1) begin cycle(i*16,8'hff);guard(0,8'ha5);end
        cycle(8'h1f,8'h55);guard(15,8'ha8);
        for(j=0;j<4;j=j+1) begin
            trial(0,0,j,0);
            trial(16'hffff,0,j,0);
            trial(16'd259,16'd771,j,0);
            trial(16'd2404,16'd19446,j,0);
            trial(16'h0102,16'h0201,j,0);
            trial(16'hfffe,16'hfffe,j,0);
            trial(16'h0101,16'h0103,j,0);
            trial(16'h5aa5,16'h07ff,j,1);
        end
        for(i=0;i<n;i=i+1) trial(i,(i*9817+33823)&65535,2,0);
        if(checks!==64*(n+32) || tests!==n+32 || guards!==18) $fatal(1,"missing tests");
        $display("PASS trials=%0d checks=%0d guards=%0d",tests,checks,guards);
        $finish;
    end
endmodule
`default_nettype wire
