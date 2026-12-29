# Choosing a circuit and planning a device sample

**Decision — HOLD.** The issued data let us compare placement decisions in a timing model. No Silicon Verdict measurements enter this study. Three independent chips would be useful for rehearsal and for identifying large discrepancies. Even three verified successes cannot support a claim that 90% of a population passes with 95% confidence.

[Plan before the extension](https://github.com/nazeeh111/Silicon-Verdict/commit/9eb3d8674da17b8e1296c45a702a3f3edff393e5) · [How to run a future study](operator.md) · [Selection results](results.json) · [Source costs](../estimates/probes.csv) · [Every slow-corner choice](choices.csv) · [Enrollment requirements](enrollment.json)

## Separate intervals can conceal a certain ranking

Consider the already disclosed [two four-way layouts](../../../asic/fourway/). A policy chooses one implementation of the same byte recurrence on each assignment. A choice such as Binary / Signed means Binary in the original layout, Signed in the exchanged one. Four policies always use the same method. Sixteen policies can distinguish the assignments. Lower required period is better. The loss in a context is the excess over the best of the four methods. The score is the largest loss across the specified contexts.

For input and bit `w00717-2`, widen each modeled period by ±25 ps. The same uncertain value must be used whenever two policies refer to the same implementation, assignment and corner.

| Policy | Lowest possible worst loss | Highest possible worst loss |
|---|---:|---:|
| Binary / Signed | 226.179 ps | 326.179 ps |
| Binary / Direct | 292.670 ps | 392.670 ps |

The intervals overlap. Subtracting the smallest loss in the second row from the largest in the first gives +33.509 ps. On one common table, the largest possible difference is **−16.491 ps**. Binary / Signed wins by at least that margin. These are model comparisons with a specified rectangular uncertainty set. There is no fitted process distribution here.

Among 818 conditional probes and 240 directed comparisons per probe (196,320 total), the separate ranges establish 67,927 strict inequalities. The simultaneous calculation establishes 70,800. That is **2,873 additional strict comparisons on 315 probes**. Another 24,646 directed cases become weak inequalities that can still tie. Counts include repeated costs and comparisons involving a common choice on one assignment. They are not independent observations.

## Does that change the optimizer?

The test uses a different policy for each probe, selected using only its fast and typical costs. Each rule then faces the slow-corner costs on both assignments for that same probe. We compare the maximum excess in picoseconds. Wins and losses refer to a smaller or larger score than the nominal rule, with equality counted separately.

| Rule | Mean, 818 probes | Worst | Wins / ties / losses | Mean, 126 distinct cost tables |
|---|---:|---:|---:|---:|
| Nominal minimum | 0.381 | 19.051 | 0 / 818 / 0 | 0.202 |
| Minimum upper bound | 0.381 | 19.051 | 0 / 818 / 0 | 0.202 |
| Common method, nominal | 49.837 | 336.478 | 5 / 481 / 332 | 63.403 |
| Common method, upper bound | 49.837 | 336.478 | 5 / 481 / 332 | 63.403 |
| Binary / Binary | 189.837 | 877.833 | 5 / 433 / 380 | 161.377 |
| Signed / Binary | 417.177 | 803.101 | 0 / 0 / 818 | 278.438 |
| Skew / Skew | 606.647 | 1,355.904 | 0 / 32 / 786 | 376.407 |
| Direct / Direct | 627.693 | 1,283.389 | 0 / 0 / 818 | 350.417 |

**The uncertainty-aware choices never changed.** For a common radius $r$, any policy with positive nominal maximum excess has upper loss equal to its nominal value plus $2r$. The worst row can move the chosen method up and its competitor down. A policy with zero nominal loss has upper loss at most $2r$. Only a nominal tie at zero permits a different winner under the specified tie rule. Here that rule never changed either selection. Better comparison bounds have not improved this optimizer.

The input-specific result answers a diagnostic question. A chip need not be able to select a different implementation on every input. The static reference chooses Signed / Binary and has zero worst loss there even after widening. When one policy must serve **all** 818 probes, Signed / Binary minimizes upper loss at 853.101 ps, but no policy is strictly best on every allowed table. Among the four common choices Signed has the smallest upper loss, 909.938 ps. A method can win one endpoint and lose another. All these layouts and outcomes were available before the extension. The slow-corner calculation is retrospective, with no prospective or physical performance claim.

## Why the bound is sharp

Let $x_{si}$ be the required period of method $i$ in context $s$ (one assignment, corner and probe, or one enrolled condition in a future trial). Let $m_s$ be the minimum of the four periods. Policy $A$ incurs

$$
R_A=\max_s(x_{s,A(s)}-m_s).
$$

Every entry varies in its own closed interval $[l_{si},u_{si}]$. Write $H_{sA}$ for the maximum possible row excess of $A$. This is the positive part of $u_{s,A(s)}-\min_{j\ne A(s)}l_{sj}$. Likewise $L_B$ is the maximum over rows of the positive part of $l_{s,B(s)}-\min_j u_{sj}$. It is the smallest achievable $R_B$, since the minimizing choices on different rows can be made simultaneously.

For a pair of policies use $D_s=0$ if they choose the same method on row $s$. Otherwise use $D_s=u_{s,A(s)}-l_{s,B(s)}$. Then

$$
\max_x(R_A-R_B)=\max_s \min\{H_{sA}-L_B,\ D_s\}.
$$

To see the upper bound, take a row attaining $R_A$. Subtracting $R_B$ removes at least $L_B$ and at least the row excess of $B$. In the latter subtraction the common best period cancels. For equality, choose the maximizing row on the right, put method $A(s)$ at its upper endpoint and every other method there at its lower endpoint. This attains $H_{sA}$ and $D_s$ together. In all other rows put the method selected by $B$ low and each competitor high. The resulting $R_B$ is the larger of $L_B$ and its realized excess on the chosen row. Thus that one realization attains the bound. Negate the reversed comparison for the lower endpoint. The formula does not require a unique winning method or a unique worst row.

The [production program](loss.py) stores the index of that maximizing row. The [independent reader](check.py) enumerates all 16 endpoint choices in each row and uses prefix and suffix maxima of the other rows to replay each pivot. It verifies both sensitivity radii over eight reference sets and 818 probe sets, including the 16 self-comparisons in each matrix. There are **422,912** ordered bounds with an attaining index. The 196,320 figure above excludes self-comparisons, reference sets and the zero-radius control. Correlating errors across different entries could shrink the set. These bounds are sharp for the declared box only.

## Reproduce

Use Python 3.12 or later at the root. The first command replays the underlying archived netlist queries. The isolated reader imports only the standard library and starts with the pinned costs. No tools connect to hardware.

```sh
p=bench.fourpair.pilot
python3 -B -m "$p.compare" --raw
python3 -IB bench/fourpair/pilot/check.py
python3 -B -m "$p.compare" --pair w00717-2 25000 9 8
python3 -B -m unittest -v "$p.test_pilot"
```

The four arguments to `--pair` are group key, radius in femtoseconds, left policy index and right policy index. Consult `policies` in [results.json](results.json). Policies use zero-based indices in row-major order with Direct, Signed, Binary and Skew on each axis. Group keys are individual probes or `static/` and `pooled/` followed by `all`, `ff`, `tt` or `ss`. The printed rows give the original four values and a feasible joint replacement. The two losses use the same table. One picosecond is 1,000 femtoseconds.

[certificates.json.z](certificates.json.z) is zlib-compressed canonical JSON. Under each radius and group the matrix element $[i][j]$ gives the largest signed excess difference in femtoseconds, then the zero-based pivot. Order the probes lexicographically, then the selected corners as fast, typical, slow and finally original then exchanged. An equal optimum uses the first attaining row. For a distinct-table score count one representative per complete 24-value table across the three corners and two assignments. The [earlier assignment analysis](../../../benchmark/assignment/) covers the static choice and perturbations shared by method across contexts.
