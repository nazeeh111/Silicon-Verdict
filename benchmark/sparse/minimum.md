# The search cost can be minimized exactly here

In the [registered compressor panel](plan.md), the smallest attainable cost for p products is **64 + 10p**. This is a property of this particular abstract gate cost. The nonlearned propagate/generate implementation also attains the minimum in the Boolean instruction set. Nothing about this calculation makes the minimizer uniquely fast, especially after synthesis.

## Constructive upper bound

Write the three phased terms as a, b and c. Generate the p products. Form t = a XOR b, low = t XOR c, g = a AND b and h = t AND c. The carry is g OR h, implemented as one signed AND with output inversion. This uses two XORs and p + 3 ANDs. Inverting an operand at a signed AND merely changes its code. An inverted operand at an XOR toggles the output phase, which can be propagated into every subsequent use. The [witness generator](optimum.py) verifies all 32 phases and product counts against the arithmetic specification.

## Why fewer points are impossible

1. Consider the three-bit unphased problem. Bit r of a truth column is the value on row r. The inputs have columns AA, CC and F0 in hexadecimal, and the two required columns are 96 and E8. Input inversion is free by phase propagation, so an optimum for any mask gives one for mask zero and conversely.
2. Take the least costly realization of each *state*, where a state records a set of available truth columns modulo complement. Two equal states have identical possible continuations because fanout is free. A gate that computes a constant or duplicates an available literal can be deleted. Using a constant or the same signal twice produces only such a redundant result. There is no need to delete an earlier column, even after its last use. Thus a useful gate always adds a new element, and two programs reaching one state have the same number of useful gates.
3. From each state, try all unordered pairs and every signed AND or XOR. Keep only states whose cost plus ten per still missing output is at most 63. Each gate emits one truth column, so this pruning cannot discard a feasible answer. The numbers of retained states at depths 0 to 5 are 1, 15, 180, 1,987, 8,309 and 243. There is no sixth layer and no state containing both targets. A positive control at 64 succeeds.
4. An independent [SAT formulation](bound_sat.py) uses arbitrary selectors over previous values and gate kinds, with both output polarities available. It never merges states by truth function. The budget of 63 permits at most six gates. Check sizes 4, 5 and 6. A shorter realization could be padded to four gates by adding unused ANDs. Even three XORs plus a padding AND cost only 61. All three satisfiability problems at 63 are infeasible and a five-gate instance at 64 is feasible. [Practical Exact Synthesis](https://si2.epfl.ch/demichel/publications/archive/2018/Practical%20Exact%20Synthesis.pdf) describes the general method.
5. Now set one fresh input of each of the p independent products to one. The remaining problem is the phased three-bit problem. At each restriction the selected variable is essential to the current function, so it must be used. Neither output can be that literal alone. Its first gate becomes a constant, a wire or an inverted wire. Removing that gate saves at least ten. Apply restrictions sequentially so that a later restriction cannot claim credit for an already removed gate. Hence every original solution costs at least 64 + 10p. This reduction does not require the original circuit to contain visibly separate product gates.

## Results

The two [archived CPU runs](execution.md) agree on all first costs and solution counts. Sparse found 24 minima and missed eight tasks. Dense found 18 minima, six suboptimal solutions and missed eight. Shifted experts found 20 minima, four suboptimal solutions and missed eight. The nonlearned compatibility search found valid programs on all 32, each 14 points over the minimum. It is one particular beam heuristic. A five-instruction full adder is a stronger conventional control.

## Reproduction

```sh
python3 -B -m benchmark.sparse.optimum
python3 -B -m benchmark.sparse.bound_sat
python3 -B -m benchmark.sparse.row_audit
```

The first check uses the Python standard library. The second requires Yosys. The third verifies the archived search results. The correspondence stops at the local program. Word-level addition, mapping, registers and wires introduce costs outside this proof.
