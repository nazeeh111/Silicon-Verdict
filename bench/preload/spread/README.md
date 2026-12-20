# Repeating a test without keeping the copies together

[Explore each launch](https://nazeeh111.github.io/Silicon-Verdict/preload/) · [Plan before solving](https://github.com/nazeeh111/Silicon-Verdict/blob/9d1fc149048664fb1ab59eba53f43736b1616d31/bench/preload/spread/plan.md) · [Price and tour checker](certificate.py) · [All 49 comparisons](summary.json) · [Linux simulation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50608658973/job/156159777398)

**Allowing copies anywhere saves 228 to 440 writes at the 38 positive-budget endpoints.** The largest share of the grouped cycle is 440 of 301,323 rising edges, about 0.146%. The two claims about savings survived all 38 comparisons. The coverage goal also passed. The other 11 endpoints have no repeats. All budgets come from the earlier [sensitivity calculation](../../../manufacturing/toggles/mixture/turnover.md). The experiment reuses those inputs and circuit designs.

## Exact prices

A full pass contains 65,536 words. Add $k$ extra visits to exactly one designated word $w$. Every trial retains one launch, one clear, one arm and both pairs of complete stopped scans in the [specified interface](../../../asic/mixed/protocol.md). Begin with zero and restore zero. When equal words must be adjacent, the [grouped proof](../README.md) gives $98{,}739+3k$ data broadcasts. With arbitrary placement the exact number is

$$W_w(k)=98{,}739+3k-S_w(k),\qquad E_w(k)=295{,}347+6k-S_w(k).$$

$E$ includes all cyclic rising edges. Each complete program also uses four startup edges and $64(65{,}536+k)+32$ stopped read bytes. Savings cannot be converted to time without specifying the reader and the edge source.

| Repeated word | $S_w(k)$ in writes | First saturated $k$ | Cycle joins |
|---:|---|---:|---:|
| 4,794 | $\min(k,308)$ | 308 | 6 |
| 6,558 | $\min(k,228)$ | 228 | 6 |
| 23,709 | $\min(k,269)$ | 269 | 5 |
| 65,357 | $\min(2k,k+8,440)$ | 432 | 8 |

Each row covers all 262,145 integer choices from 0 through 262,144. All 1,048,580 word and count pairs have matching upper and lower bounds. The $k=0$ comparisons share the same tour. These are deterministic certificates for this register interface. No claim extends to an arbitrary mix of repeated words.

## How to check the minimum

A transition $i\to j$ earns $s_{ij}$ matching bytes from zero to three, defined in the [uniform study](../README.md). Assign prices $x_i,y_j$ satisfying $s_{ij}\leq x_i+y_j$ on every legal edge. Count each price once per visit to its endpoint. This bounds savings in every connected tour and every disconnected assignment by

$$B(k)=\sum_i(x_i+y_i)+k(x_w+y_w).$$

The nine price vectors give the minimum of two or three such lines per word. In each binary file one vector is 65,536 bytes in word order. A byte encodes $x+4y$, with each price an integer from 0 through 3. The reader checks every possible single match by counts of zero-priced low and high byte classes, excluding the diagonal. It enumerates targets that match at least two bytes. Each allowed self-loop at $w$ saves zero, so nonnegative prices suffice for that loop.

**Why connectivity matters.** A balanced but disconnected assignment could require resets between components. Starting from the [verified uniform cycle](../cycle.bin), the solver augments one visit along a path of price-tight edges. It sometimes needs to swap the heads of two tight edges to reconnect a detached component. If no augmenting path exists it updates the prices from the reachable sets. The checker never has to trust this search. Every row of the text witness gives a path length, its source list, the number of exchanges and triples $(a,b,t)$ exchanging $a\to u,b\to t$ for $a\to t,b\to u$. The path redirects each old successor to the preceding source, starts at $w$ and ends by entering $w$.

The [separate checker](certificate.py) validates edits and degrees, computes exact savings and checks every prefix for weak connectivity by edge lifetimes and reversible set unions. A connected balanced directed multigraph admits an Euler tour. The cost reaches the price bound at all 1,241 graphs through saturation, counting the starting graph for each word. Each additional copy can use a zero-saving loop and the horizontal bound stays tight. Cutting the tour at zero gives an executable order for the command compiler.

**Unsuccessful attempt.** [The first construction](construct.cc) sought one fixed order of distinct words per case that could be extended by insertion alone while meeting its selected bounds at all counts. Its restricted graph matched only 65,349, 65,386, 65,393 and 65,422 of 65,536 sources in table order. It certified none. That diagnostic does not exclude other fixed orders under different bounds. [The successful search](extend.cc) can redirect more than one edge for each additional visit.

## Reproduce from the repository root

~~~sh
python3 -B -m bench.preload.spread.streams
python3 -B -m bench.preload.spread.evidence
python3 -B -m unittest -v bench.preload.spread.test_spread bench.preload.test_readback
python3 -B -m bench.preload.readback --recover build/stopped-derived
python3 -B -m bench.preload.export
node test/preload.cjs
~~~

The first command checks all prices and tours and compiles the two extremal programs. The second checks the pinned records. Add `--fetch` to the second command to compare them with the published Linux job annotations while available. The restored byte files in a fresh directory are **reconstructions**. An independent decoder calculates them from the order and matches the digest for each of the six simulator observations. That count includes the four [uniform observations](../README.md). The browser test recomputes the orders, every command and every response at all three distinct workloads. The order download uses unsigned little-endian 16-bit words.

Regenerate all nine price vectors and the edits with C++17 or replay an individual workload on the Swapped gate model with Icarus Verilog.

~~~sh
mkdir -p build/repeated
c++ -std=c++17 -O2 bench/preload/spread/extend.cc -o build/repeated/extend
build/repeated/extend bench/preload/cycle.bin build/repeated
for w in 4794 6558 23709 65357; do
  for ext in bin txt; do
    cmp "build/repeated/word-$w.$ext" "bench/preload/spread/word-$w.$ext"
  done
done
for label in fewest most; do
  out="build/repeated/$label"
  python3 -Bu -m bench.preload.spread.simulate "$label" "$out"
  python3 -Bu -m bench.preload.readback --compare "$label" "$out"
done
~~~

The [fewest](fewest-gate.json) and [most](most-gate.json) labels refer to writes saved. The two gate runs returned 5,749,536 and 4,258,080 stopped bytes respectively. Each rejected four planted faults. The first Linux trials published summaries and digests. The [manual replay](../../../.github/workflows/checkout.yml) with `full_preload` now compares the fresh files byte by byte and retains the actual simulator readouts and fault logs for a limited period. Files named `observed.bin` come directly from the simulator. A separate reader checks the commands before comparing responses. No propagation delays or physical devices enter this functional check. Reordering changes transitions and possibly heating, so a time-dependent or energy study needs a separate prediction and test.
