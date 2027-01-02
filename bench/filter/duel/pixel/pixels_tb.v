module tb;
  reg [7:0] a, b;
  wire [7:0] y;
  integer i,j,desired;
  top u(.u(a), .v(b), .y(y));
  initial begin
    for (i=0;i<=255;i=i+1)
      for(j=0;j<=255;j=j+1)begin
        a=i; b=j; #1;
        desired=$rtoi((3.0*i+5.0*j)/8.0+0.5);
        if(y!==desired[7:0]) $fatal(1,"Pixel %0d %0d gave %0d, expected %0d",i,j,y,desired);
      end
    $display("All 65536 pixels agree with nearest integer, ties upward.");
  end
endmodule
