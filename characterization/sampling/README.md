# Can the reader distinguish the better clock correction?

[Try the clock explorer](https://nazeeh111.github.io/Silicon-Verdict/clock/) · [Frozen question](https://github.com/nazeeh111/Silicon-Verdict/commit/405cc7fd16ca99cc7f1eb58fe4b206a3079455a5) · [All phase decisions](records/study.json) · [Exact crossings](records/separation.csv) · [Certificate](records/separation.json) · [What changes with a calibrated edge?](../edgecal/)

**A reader can pass a 25 ps interval check and still miss a 7 ps decision.** In [32 coupled simulations](../transport/), the command from the inverse model placed the internal period closer to 1,532 ps than the fixed offset did. Even an arbitrarily chosen set of sample times cannot certify that advantage using the specified threshold brackets on these traces at a 1% voltage band and 2 ps interval allowance. This is a limitation of the observation rule applied to saved simulated voltages. It gives no specification for a physical instrument.

## Two separate tests

The [plan](plan.md) precedes this analysis. Both the coupled calculations and an earlier wide check were already available. The eight rates are the primary diagnostic. The [continuous rate analysis](resolution.md), binary64 sensitivity calculation and interval proof below are supplementary. The [earlier synthetic study](../../bench/lineage/sampling/) addresses worst-case time spans. This study uses the piecewise-linear voltages in the retained solver output.

Each of two physical layouts in the simulation has two inputs, four commands and two numerical settings. Each row uses all 32 cases. The pad target is the external command. The modeled terminal target is 1,532 ps for the three short commands and 5,000 ps for the wide guard. Only the pad is an intended point of observation. The internal clock is a hypothetical channel in the historical carrier model.

1. Can the reader put the **whole interval** within 25 ps of its target? Every case returned valid brackets containing the interpolated period at all phases at every listed rate. That by itself does not place the bracket close enough to the target.
2. At the terminal, can we certify that **the largest possible inverse error is below the smallest competing error**, across phases and both numerical settings? Each of the four comparisons per policy covers one layout and input. Both 160 and 320 GSa/s separate the inverse from the plain command in all four comparisons. No tested rate separates it from the fixed offset. A valid observation remains eligible for this comparison even when it misses the 25 ps target.

| Rate (GSa/s) | Pitch (ps) | Pad, any phase | Pad, all phases | Terminal, any phase | Terminal, all phases |
|---:|---:|---:|---:|---:|---:|
| 16 | 62.5 | 0 | 0 | 0 | 0 |
| 32 | 31.25 | 0 | 0 | 0 | 0 |
| 40 | 25 | 0 | 0 | 0 | 0 |
| 64 | 15.625 | 32 | 0 | 24 | 0 |
| 80 | 12.5 | 32 | 16 | 24 | 8 |
| 100 | 10 | 32 | 32 | 24 | 24 |
| 160 | 6.25 | 32 | 32 | 24 | 24 |
| 320 | 3.125 | 32 | 32 | 24 | 24 |

At 64 GSa/s a favorable phase can hide a problem. A phase hitting one rise exactly needs two sample pitches to bracket it and at least one for the other rise. The tolerance must therefore be at least $1.5h+u=25.4375$ ps to cover all phases. For comparison, at [the listed BRICC rate](https://bricc.ece.vt.edu/equipment_facilities.html) of 16 GSa/s even **one** observation needs at least $h+u=64.5$ ps. The all-phase floor is 95.75 ps. These are mathematical floors before bandwidth, jitter, loading or calibration error. No device was connected.

The [exact-voltage](records/sampling.csv) and [rounded-mV](records/sampling-mv.csv) calculations agree on the 512 fixed decisions. Between rates the qualifying set can split. For all commands together at the pad, the first allowed range begins just above 84.65945 GSa/s. In the rounded calculation every rate from 100 through 320 qualifies. There are 110 distinct ranges versus 109 with exact voltages. A change smaller than $10^{-15}$ GSa/s immediately below 100 can split one range. That distinction tests endpoint conventions and has no instrument significance. The plain command misses the terminal target by more than 44 ps, so no interval containing its actual period can qualify all four commands there.

## Why increasing the rate cannot settle the close comparison

This argument needs no assumption about the distribution of phase. The reader uses only the last definitely low and first definitely high samples on each rise. Write $l_i,r_i$ for entry into and exit from the closed 49–51% band on rise $i$. For any accepted sample schedule, the first definitely high sample after the second transition is later than $r_2$. The last definitely low sample before the first transition is earlier than $l_1$. The upper endpoint $U$ of the reported period interval must satisfy

$$U > q+u, \qquad q=r_2-l_1.$$

Let $b$ be the fixed correction, $c$ the inverse and $t=1532$ ps. The actual periods satisfy $P_b<t<P_c$. The intervals contain their periods. A guaranteed lead would require a positive value of

$$A=\min_{x\in I_b}|x-t|-\max_{y\in I_c}|y-t|.$$

The first term is $[t-U_b]_+$ because $I_b$ contains a point below $t$. The second term is at least $U_c-t$. Hence

$$A < [t-q_b-u]_+ - (q_c+u-t).$$

| Quantity across the terminal traces | Value (ps), rounded |
|---|---:|
| Minimum $q_b$ | 1,527.300793 |
| Minimum $q_c$ | 1,534.697719 |
| Largest upper bound for $A$ at $u=2$ | −1.998512 |
| Necessary ceiling on $u$ for a positive lead | 1.000744 |
| Smallest maximum transition band duration | 2.618152 |
| Upper bound for the all-phase lead with uniform pitches, $u=0$ | −3.234815 |

The [independent calculation](separation.py) uses exact fractions and all $8\times8$ pairings, including different layouts and settings. These 64 overlapping pairings bound the matched comparisons. They are not independent replications. The bound already fails with favorable timing, even on nonuniform grids. Bringing $u$ below $t-(q_b+q_c)/2$ is necessary and may still be insufficient.

Even if $u=0$, a uniform grid that must work for **every** phase has another limit. Its pitch must exceed its largest closed transition band duration $W$, or some phase can put two ambiguous samples in a row. The [maximum upper endpoint](resolution.md) over phases is $(\lfloor q/h\rfloor+2)h+u>q+h+u$. For independent phases use each command's own maximum and replace $u$ in the preceding bound by the smallest $W$ in the table. The resulting all-phase bound is still negative, even with different pitches. A joint timing model with calibrated slope information or a different uncertainty band changes the hypotheses and requires a fresh check. This proof makes no assertion about every possible clock reader.

## Reproduce

Run from the project root with Python 3.11 or later. Omit `--solve` to run the stored checks without Z3 and cvc5.

```sh
python3 -B -m characterization.sampling.audit
python3 -B characterization/sampling/separation.py --solve
python3 -B -m characterization.sampling.logic --solve
python3 -B -m unittest characterization.sampling.test_phase characterization.sampling.test_pitch characterization.sampling.test_separation -v
python3 -B -m characterization.sampling.book
node test/clock.cjs
```

To enumerate directly from the archived simulation output, use the following commands with Git network access. Each layout includes plateau checks, all boundary phases and CSV input to the existing operator reader at selected phases. Use `--raw` in place of `--fetch` on the audit when the evidence branches already exist locally. The display step also rebuilds the compact traces used by the explorer.

```sh
for layout in four exchange4
do
  python3 -B -u -m characterization.sampling.audit --layout "$layout" --fetch
  python3 -B -u -m characterization.sampling.display --layout "$layout"
done
```

The [pitch checks](lattice.smt2) and [interval checks](separation.smt2) ask both solvers to find counterexamples to scalar inequalities and include satisfiable controls. The extraction, ordering of actual crossings, domain restrictions and binding of data to layouts are checked separately in Python. No solver result attests to hardware access or the fidelity of the carrier model.
