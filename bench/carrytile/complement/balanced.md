# Optimal contrast in a slice of any width

Suppose we can choose a stored word $Q$ but must preserve the propagate mask $P=A\oplus Q$ of an adder test. Which $Q$ makes as many bits as possible change in the worst of the four results? A slice of $n$ consecutive bits starts with either incoming carry $t$. Within this slice let

$$
S_t = ((P\oplus Q)+Q+t)\bmod 2^n,\qquad B_t=t(2^n-1).
$$

For each $Q$ take the minimum of its Hamming distances from $S_0,S_1,B_0,B_1$. Call the largest such minimum $D_n(P)$. Both operands are complemented together in a paired experiment. This swaps and complements the two sums and exchanges the two bypass distances, preserving the minimum.

**Result.** Let $m=\lfloor n/2\rfloor$. Then $D_n(P)=m$ unless $n$ is even and $P$ has exactly one zero. In that case $D_n(P)=m-1$. The [constructor](balanced.py) visits the bit positions once and returns an attaining $Q$ even for the exceptional masks.

This answers the single-slice problem. A particular bit can still hide a missed write. The [paired observation problem](margin.md) also requires witnesses for specified pairs of positions. It can impose stricter limits.

## Proof

The two bypass distances sum to $n$, giving the upper bound $m$. First take $n=2m$. If all bits propagate, the two sums are complementary constants and any weight-$m$ word works. Otherwise let $r$ be the least zero position, numbering from zero. Exchange the members of the pair to take $Q_r=0$. This bit stops the carry. The low $r$ sum bits equal $1-t$, bit $r$ equals $t$ and higher sum bits are independent of $t$.

### Exactly one zero

All high bits propagate the zero leaving the stop. Thus $S_0$ has ones everywhere except at $r$. A weight-$m$ preload disagrees with it in exactly $m-1$ bits. Any other weight already loses at a bypass. To attain the bound, put $u=\lceil r/2\rceil$ ones below the stop and $m-u$ above it. These counts fit both regions. The distance to $S_1$ is $m-r+2u\ge m$.

### At least two zeros

Above $r$, first choose every stored bit opposite the local sum bit. This makes the high bits disagree for either carry. To see how to do it, start with carry zero. At a propagating position choose the incoming carry as the stored bit. At another zero of $P$ choose the opposite of the incoming carry. In both cases the outgoing carry equals the chosen bit. At least one high bit is one because there is another stop.

Write $h=2m-1-r$ for the number of high bits and $w$ for their current weight. A propagating position is adjustable because changing its stored bit while preserving $P$ does not change the carry or any sum bit. If we adjust $e$ such positions and put $u$ ones below $r$, the distances to the two sums become

$$
d_0=2m-1-u-e,\qquad d_1=2m-r+u-e.
$$

We must reach weight $m$. The high sequence, prefixed with the zero at $r$, repeats its preceding bit exactly at the adjustable positions. This yields three cases.

1. If $0\le m-w\le r$, take $u=m-w$ and $e=0$. Since $1\le w\le h$, both distances are at least $m$.
2. If $w<m-r$, take $u=r$ and turn $e=m-r-w$ high zeros into ones. At most $w$ high zeros have a preceding one, so at least $h-2w=2e+r-1\ge e$ are adjustable. The resulting distances are $m+w-1$ and $m+r+w$.
3. If $w>m$, take $u=0$ and turn $e=w-m$ high ones into zeros. At most $h-w+1$ high ones have a preceding zero, so at least $2w-h-1=2e+r\ge e$ are adjustable. Now $e\le h-m=m-1-r$ makes both distances at least $m$.

All three choices keep the two bypass distances at $m$. This proves the even-width statement.

### Odd widths

For $n=1$ the upper bound is zero. For $n=2m+1$ use the construction on the low $2m$ bits. Every distance is already at least $m$ unless those bits contain exactly one stop. In that exceptional prefix only the first sum falls short and the carry into the top bit is zero for either input. Make the top stored bit the opposite of the top propagate bit. It disagrees with both top sum bits and restores the missing unit. The bypass distances stay at least $m$.

## Consequences for the test chip

The three row families have zero, alternating and one upper bits. In the byte containing the first stop, a single zero occurs at local position 7 in family 0, at 6 or 7 in family 1, and at every stop in family 2. These eleven cases each recur in four byte positions. Thus **44 of 99 rows** have a byte that cannot attain four. The three rows with all 32 bits propagating have no stop.

A second obstruction affects universal paired coverage. Among the remaining byte types, five have positions that are opposite in every legal stored byte. They are the stops at 4, 5 or 6 in family 0 and 4 or 5 in family 1. A constant bypass cannot change both positions together. Repeating these cases at four byte offsets rules out 20 more rows. The [budget proof](margin.md) checks the remaining multi-position constraints.

For example $P=\mathrm{EF}_{16}$ at width eight has one zero. The construction returns $Q=\mathrm{63}_{16}$ with distances $3,4,4,4$. In contrast $P=\mathrm{0F}_{16}$ admits $Q=\mathrm{A3}_{16}$ with distances $5,6,4,4$. In the latter case every normalized legal byte has bits 4 and 5 opposite.

## Check the result

~~~sh
python3 -B -m bench.carrytile.complement.balanced --width 8 --propagate 0xef
python3 -B -m bench.carrytile.complement.balanced --octets
python3 -B -m bench.carrytile.complement.balanced --width 16
python3 -B -m unittest -v bench.carrytile.complement.test_balanced
~~~

The tests enumerate all preloads for all masks through width nine, including unbalanced words. They also check both complementary inputs with a separate bitwise carry recurrence for selected widths up to 2,049. The width-only command checks both members for every propagate mask of that width. The proof covers arbitrary positive widths. These are logic results and do not measure timing, activity at internal gates, readout errors or energy.
