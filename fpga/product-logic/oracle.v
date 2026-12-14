`default_nettype none
module prove_products(input wire [15:0] q, output wire bad, edited);
    wire [15:0] a,b,c;
    wire [15:0] want=q[15:8]*q[7:0];
    multiply_operator x(q,a);
    multiply_published y(q,b);
    multiply_proposed z(q,c);
    assign bad=(a!=want) || (b!=want) || (c!=want);
    assign edited=(a!=want) || (b!=want) || (c!=(want^16'h0040));
endmodule
`default_nettype wire
