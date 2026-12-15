`timescale 1ns/1ps
`default_nettype none

// Independent arithmetic checker. The build fills only the two assignment tables.
module tb;
    reg clk=0, rst_n=0, ena=1;
    reg [7:0] ui=0, uio=0;
    wire [7:0] y, dout, oe;
    integer tests=0, checks=0, guards=0, i, j, k, n, limit, fault;
    reg [15:0] pair;
    tt_um_silicon_verdict dut(.ui_in(ui),.uio_in(uio),.clk(clk),.rst_n(rst_n),
        .ena(ena),.uo_out(y),.uio_out(dout),.uio_oe(oe));

    function automatic [7:0] oracle(input integer lane, input [7:0] a, b,
                                    input [3:0] mask);
        reg on;
        begin
            case(lane)
// ADDRESS_MAP
                default: on=1;
            endcase
            case(lane)
                0: oracle=a;
                1,14: oracle=a^b;
                2: oracle=(b*2+1-(b>>7))&255;
                3: oracle=(b>>1)+((1-(b&1))*128);
                4: oracle=255-b;
                5: oracle=255-a;
                default: oracle= on ? ((21*a+25*b)&255) : b;
            endcase
        end
    endfunction

    task automatic pulse(input [7:0] op, input [7:0] value);
        begin
            ui=value; uio=op; #30 clk=1; #30 clk=0; #30;
        end
    endtask

    task automatic check_byte(input [7:0] sel, input [7:0] want);
        begin
            uio=sel; #40;
            if (y!==want || oe!==0 || dout!==0)
                $fatal(1,"trial=%0d lane=%0d expected=%0d actual=%0d",tests,sel,want,y);
            checks=checks+1;
        end
    endtask

    task automatic trial(input [7:0] a, b, input [3:0] mask, input separate);
        integer lane, edges, t, scan;
        reg [7:0] expected;
        begin
            tests=tests+1;
            for(edges=0; edges<4; edges=edges+1) begin
                pulse(8'h1f,b);
                if(separate)
                    for(lane=0;lane<15;lane=lane+1)
                        pulse(8'h10+lane,b+37*lane);
                pulse(8'h30,a);
                for(t=0;t<edges;t=t+1)
                    if(!(fault==1 && tests==1 && edges==2 && t==1))
                        pulse(8'h20+mask,a);
                if(fault==2 && tests==1 && edges==2) pulse(8'h20+mask,a);
                for(scan=0;scan<2;scan=scan+1) begin
                    for(lane=0;lane<15;lane=lane+1) begin
                        expected= separate ? b+37*lane : b;
                        for(t=0;t<edges;t=t+1)
                            expected=oracle(lane,a,expected,mask);
                        if(fault==3 && tests==1 && edges==2 && lane==12)
                            expected=expected^1;
                        check_byte(lane,expected);
                    end
                    check_byte(15,8'ha0+(1<<edges)-1);
                end
            end
        end
    endtask

    initial begin
        if(!$value$plusargs("n=%d",limit)) limit=256;
        if(!$value$plusargs("fault=%d",fault)) fault=0;
        if(limit<1 || limit>65536) $fatal(1,"invalid frame");
        pulse(0,0); rst_n=1;
        for(k=0;k<15;k=k+1) check_byte(k,0);
        check_byte(15,8'ha0);
        pulse(8'h1f,8'h55); check_byte(15,8'ha8);
        pulse(8'h30,0); check_byte(15,8'ha0);
        pulse(8'h20,0); check_byte(15,8'ha1);
        pulse(8'h20,1); check_byte(15,8'ha3);
        pulse(8'h20,2); check_byte(15,8'ha7);
        pulse(8'h20,3); check_byte(15,8'ha7);
        pulse(0,0); check_byte(15,8'haf);
        ena=0; pulse(8'h30,0); check_byte(15,0);
        ena=1; check_byte(15,8'haf);
        for(k=4;k<16;k=k+1) begin
            pulse(8'h30,0); pulse((k<<4)+15,85); check_byte(15,8'ha8);
        end
        guards=checks; checks=0;
        trial(0,0,15,1); trial(255,255,15,1);
        trial(123,19,15,1); trial(82,171,15,1);
        for(i=0;i<33;i=i+1) begin
            case(i)
// REF_DRAW
                default: $fatal(1,"missing draw");
            endcase
            for(j=0;j<16;j=j+1)
                trial(pair[7:0],pair[15:8],j,0);
        end
        for(i=0;i<limit;i=i+1) begin
            n=(i*521+1037)&65535;
            trial(n[7:0],n[15:8],15,0);
        end
        if(tests!=limit+532 || checks!=128*(limit+532) || guards!=37)
            $fatal(1,"incomplete scoreboard");
        $display("PASS trials=%0d checks=%0d guards=%0d",tests,checks,guards);
        $finish;
    end
endmodule
`default_nettype wire
