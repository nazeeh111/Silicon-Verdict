/* Direct exhaustive reference, independent of the bit-sliced RTL verifier.
   Compile as C99. Output twelve little-endian truth tables on stdout. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
static uint8_t bits[12][1u<<17];
int main(int argc,char **argv) {
 if(argc!=3)return 2;
 int a=atoi(argv[1]),b=atoi(argv[2]);
 if(!(3<=a&&a<b&&b<=31&&(a&1)&&(b&1)))return 2;
 for(unsigned s=0;s<1u<<20;++s){
   int x0=s&31u,x1=(s>>5)&31u,x2=(s>>10)&31u,x3=(s>>15)&31u;
   int y=a*(x0-x3)+b*(x1-x2);
   if(y < -2048 || y > 2047)return 1;
   for(unsigned j=0;j<12;++j)
     bits[j][s>>3]|=((((unsigned)y)>>j)&1u)<<(s&7u);
 }
 return fwrite(bits,1,sizeof bits,stdout)==sizeof bits?0:1;
}
