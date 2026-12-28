    // SPDX-License-Identifier: Apache-2.0
    // Return the logical operand. The stored result after capture is unencoded.
    function automatic [31:0] decode(input [31:0] stored,input bit disabled);
        decode = disabled ? stored : (stored ^ LOW_BITS);
    endfunction

    task automatic stopped(input [31:0] a,q0,q1,input bit cin,input [7:0] ctrl);
        reg [31:0] raw[0:1];
        reg [31:0] answer;
        reg [7:0] bank[0:26];
        reg advanced;
        integer i,j;
        begin
            trials=trials+1;
            raw[0]=q0; raw[1]=q1;
            advanced=ctrl[6] ? cin : !cin;
            rst_n=0;
            repeat(3) pulse(0,0);
            rst_n=1;
            for(i=0;i<4;i=i+1) pulse(8'h94+i,a[8*i+:8]);
            for(j=0;j<2;j=j+1)
                for(i=0;i<4;i=i+1) pulse(8'h80+j*4+i,raw[j][8*i+:8]);
            pulse(8'h98,{7'b0,cin});
            repeat(2) pulse(8'hc0,ctrl);
            for(i=0;i<27;i=i+1) bank[i]=0;
            for(i=0;i<4;i=i+1) begin
                bank[i]=q0[8*i+:8];
                bank[4+i]=q1[8*i+:8];
                bank[16+i]=a[8*i+:8];
            end
            bank[20]={7'b1010010,cin};
            bank[21]=ctrl;
            bank[26]=8'hf1;
            ui=0;
            for(i=0;i<27;i=i+1) read_byte(i,bank[i]);
            for(i=26;i>=0;i=i-1) read_byte(i,bank[i]);
            repeat(2) pulse(8'hc1,8'had);
            for(j=0;j<2;j=j+1) begin
                answer=a+decode(raw[j],ctrl[2+j])+advanced;
                if(ctrl[7]) answer={32{advanced ^ ctrl[4+j]}};
                if(!ctrl[method(j)]) answer=raw[j];
                for(i=0;i<4;i=i+1) bank[4*j+i]=answer[8*i+:8];
            end
            bank[20]={6'b101001,cin,advanced};
            bank[22]={8{advanced}};
            bank[23]={8{advanced}};
            bank[24]=8'had;
            bank[26]=8'hf4;
            ui=0;
            for(i=0;i<27;i=i+1) read_byte(i,bank[i]);
            for(i=26;i>=0;i=i-1) read_byte(i,bank[i]);
        end
    endtask
