# When does routing uncertainty change the decision?

**Two different problems led to two different actions.** On smoothers 5–15 and 5–23, a stronger requirement left one rival unresolved. On each task, adding Fold at seed 97 settled the choice. On filter 13–31, all twelve placements were known and no design won over the complete range. The correct response there is to narrow the uncertainty or accept a bound on the loss.

[Plan recorded before extracting the graphs](https://github.com/nazeeh111/Silicon-Verdict/commit/c6f4a70f9360764e1adafa9332a7b8a7991b9a95) · [Path data](paths.json) · [Decisions and exact witnesses](decisions.json) · [Prospective queue protocol](live.md)

This is a sensitivity test on **modeled iCE40 placement delays**. The original scalar results were known. There were no board or chip measurements. The ranges below are hypothetical. The study gives no probability for their occurrence.

## The crossover

For antisymmetric coefficients 13 and 31, the two relevant worst-case periods over seeds 17, 53 and 97 are affine in the common wire multiplier $x$ on $[0.8,1.2]$. The units are picoseconds.

$$P_{\rm Direct}(x)=11547+17688x,\qquad P_{\rm Delta}(x)=12369+16722x.$$

At the nominal scale, Delta leads by 144 ps. Below $137/161$ (about 0.851) Direct wins. At $x=0.8$ Delta loses by 49.2 ps. Choosing Delta in advance still limits worst relative loss to $82/42829$, about **0.1915%**. No other fixed choice has a smaller worst loss. This calculation holds placement and routing fixed. A new placement following a change in the timing library would be a different test.

## Evidence required

Maximize the period over three seeds, then minimize over implementations. Each comparison uses the **same** $x$ for all designs. Scale each data interconnect by $x$ times a local factor in $[1-r,1+r]$. Local factors may vary independently across wires, designs and seeds. A row wins exactly when no rival can have a lower score, allowing a tie. The primary scale range is $[0.8,1.2]$. The second range is $[0.5,1.5]$.

| Known cohort | Placements | Changed paths in primary range | Exact choices, common only | Exact choices with 1% local | Same with wider range |
|---|---:|---:|---:|---:|---:|
| [Three RTL tasks](../rtl/results.md) | 27 | 1 | 3/3 | 3/3 | 2/3 |
| [Smoothing filters](../assessment.md) | 72 | 1 | 6/6 | 6/6 | 6/6 |
| [Earlier development and comparison filters](../study.md) | 216 | 27 | 17/18 | 17/18 | 15/18 |

A changed path means that the reported nominal path alone underestimates that job's longest delay somewhere on the common scale range. The largest relative underestimates, divided by the nominal path extrapolation, were respectively 0.0052%, 0.5129% and 0.4709%. Neither keeping one path per job nor testing only both endpoints falsely certified an exact overall choice in these panels. Both shortcuts fail on constructed examples in [the tests](test_decision.py). An endpoint-only check underestimated a worst ratio on one older task. No performance advantage over those approximations on unrelated inputs follows.

The three RTL winners tolerate additional local error of **3.299%** for clamp, **17.266%** for complex multiplication and **1.132%** for flag logic over the primary common range. The exact fractions in the decision file control near a boundary. The original 17 reports still suffice at 1%. Fifteen carefully chosen reports suffice in hindsight.

The original six smoothing decisions each used six reports. Their 2.01% allowance survives the primary test at 1% local error with those reports. Requiring exact choice instead keeps four of the six decisions. On 5–15 and 5–23 the first reports permit Butterfly and Delta respectively to lose by at most 0.0510% and 0.0631%. Each risk reaches its upper bound at $x=1.2$ against Fold. Adding seed 97 of Fold is sufficient and seed 53 alone fails. After the audit the best six-report subset uses Fold 97 in place of Fold 17. A retrospective minimum cannot be interpreted as advance knowledge of the right seeds.

The 315 original timing reports were each reproduced byte for byte while requesting SDF. A second placement pass requested the packed JSON too and matched every SDF and timing report byte for byte. These are **630 additional tool jobs** for reconstruction. They contribute no new independent samples.

## Verify locally

With Python 3.12 or later, run from this folder. No EDA tools or network calls are needed for these checks.

~~~sh
python3 -IB check_graph.py
python3 -IB check_decisions.py
python3 -IB ledger.py
python3 -IB study.py
python3 -IB test_decision.py -v
~~~

The first reader independently reconstructs all 315 directed setup graphs and checks the 663 path segments with 1,989 scalar longest-path computations. The second partitions each comparison at line crossings, checks the reported witnesses and rejects smaller subsets by enumeration. The other two readers reconstruct the published JSON. The tests include a deliberate interior failure, a missing crossover, altered circuitry, equality, a zero-slope case and 160 generated menus with an independent exhaustive search for cheaper evidence.

To reproduce extraction, use new directories. Supply the original or [rebuilt filter maps](../reproduce.py) and [prepared RTL maps](../rtl/README.md). The exact mode requires byte-identical mapping outputs. Omitting that flag still checks every portable timing report against the published one. A different tool installation can produce different logic or paths. Preserve such a run separately.

~~~sh
python3 -IB extract.py /path/to/replay --panel /path/to/panel \
  --smoothing /path/to/smoothing --rtl /path/to/rtl --workers 2 --exact-maps
python3 -IB placed.py /path/to/replay /path/to/check-placements --workers 2
~~~

The second step binds to original map digests. Add `--check` to either command to check its completed private work without requesting new placements. The compressed releases contain the full timing files and a projection of packed cells, sites, logic tables and connections. Installation paths and full work directories stay private. Digests bind to retained records. Local edits to both a checker and its reference inputs require an external integrity check.

## Why all scales are covered

For each path, write $a+bx$ with fixed delay $a>0$ and interconnect delay $b\geq0$. At every input pin the writer retains the upper envelope of path lines. At a common outgoing arc, adding the same delay to all the candidates preserves dominance. Topological traversal gives the exact envelope at every capture pin. Maximize across seeds for each design.

The scalar checker changes coordinates to $t=x/(1+x)$. The transformed score is a maximum of lines $a(1-t)+bt$ on $[0,1]$. On every claimed segment, equality to the chord at its endpoints bounds this convex function above. Equality at its midpoint forces it to agree on the entire interval. This includes the infinite-scale limit without sampling a tail.

For a fixed design $D$ and rival $E$ the tight ratio is

$$\max_{x\in[L,H]} \frac{P_D(x(1+r))}{P_E(x(1-r))}.$$

Nonnegative wire delays and disjoint implementations allow all wires on the chosen side to run high and all wires of one rival to run low simultaneously. This reasoning does not cover arbitrary shared local errors. Between two consecutive breakpoints of the denominator, each numerator path divided by that positive affine function is monotone or constant. Testing these interval ends suffices. The excess is the largest such ratio over rivals minus one, clipped at zero.

To find the largest safe $r$, let $k$ be one plus the allowed excess. For each chosen line $a+bx$ some rival line $c+dx$ must satisfy

$$r\leq\frac{(kc-a)/x+kd-b}{b+kd}.$$

A pair with zero denominator is checked as a constant inequality. For each chosen path maximize the right side over rival paths, then minimize that upper envelope over $1/x\in[1/H,1/L]$. The answer is the smallest such limit across all chosen paths and rivals, capped at one. If the comparison fails at zero, there is no safe radius. The independent check verifies feasibility and a tight pair with a strict change in loss for any increase.

## When more placements cannot help

For partial evidence the chosen row must be complete. One unknown there can make it arbitrarily slow. A rival's observed maximum is a valid lower bound on its eventual maximum. To minimize supporting reports for the fixed choice, solve each rival separately. At a failing scale every valid extension must add at least one placement that by itself lifts the rival high enough there. The exact search branches on all such placements. It stops without a minimum claim if its state budget is exhausted.

A candidate is already ruled out when its **observed** upper stress cost exceeds the allowed multiple of some **complete** competitor's lower stress cost at one common scale. This is also necessary for exclusion under arbitrary positive completions. Otherwise fill its own unknown entries very small and all other incomplete rows very large. A finite compact domain and strictly positive observed path bounds permit these constant completions. If the candidate has no reports at all, all its entries may be chosen very small. Thus, if every candidate has such a blocker, even complete future evidence cannot establish a fixed winner within tolerance under this model.

To minimize an impossibility proof, retain one report per design. Select some rows to complete so that every design has a blocking competitor among those rows. Completing a row with $n$ required seeds costs $n-1$ extra. Enumerating these covers gives a lower bound since each row needs a witness and each blocker must be complete. It is attainable by keeping, in every other row, one seed witnessing its inequality. The exact computation counts reports only.

## Timing model and limits

The [nextpnr iCE40 timing implementation](https://github.com/YosysHQ/nextpnr/blob/22c5adf423ecb602dfc1250d10f740ccfff0786a/ice40/arch.cc#L974-L1009) and its [SDF writer](https://github.com/YosysHQ/nextpnr/blob/22c5adf423ecb602dfc1250d10f740ccfff0786a/common/kernel/sdf.cc#L266-L314) describe the specific timing arcs. The first strict parser held 135 routes because it required every connected input to be active. A second pass found that some unused carry inputs have nonzero route delay. Three placements also had an inactive LUT input. The readers now compare every net against the packed connections and independently derive relevant pin dependencies using the [LUT truth table](https://github.com/YosysHQ/nextpnr/blob/22c5adf423ecb602dfc1250d10f740ccfff0786a/ice40/arch.cc#L1302-L1313). The released data include 267 carry input occurrences without a continuing carry arc and three inactive LUT inputs. A missing active arc still fails verification.

The score uses the single rising-edge register-to-register setup model with the harness. It includes clock-to-output, internal combinational arcs, data links and setup. It assumes the reported topology and fixed cell timing. It excludes hold, operating limits, clock-tree variation, correlated electrical changes, rerouting, physical path sensitization and manufacturing data. Unsupported timing dialects require another reader.
