# The least extra information needed to choose

Each trial has n binary labels. The user knows the joint counts after dropping any **one** label. For three labels these are the three pair tables. For four labels all four triple tables are required. All tables must describe the same enrollment, with explicit zeros. An action is a circuit that must be chosen once for the whole workload. Costs are additive over independent trials. The decision must hold for every allowed input and cost configuration. No probability distribution over workloads is assumed.

## Recover every possible workload

Let q count the all-zero label. Each supplied number fixes the sum of two cells differing in one bit. Starting at the all-zero cell, the count in every cell s is therefore

```text
count(s) = base(s) + sign(s) × q
```

The base at zero is zero. Across each edge the next base equals the given sum minus the current base. The sign is +1 for an even number of ones and −1 otherwise. The reader checks every edge, including those encountered multiple ways. Conflicting bases rule out a workload. Nonnegativity gives one lower or upper limit on q per cell. Every integer in the resulting interval gives nonnegative counts satisfying every margin. This proves both exhaustiveness and attainability. No enumeration of a long log is required.

## Price a mistake in the correct world

At fixed q the difference of two circuits' mean costs is affine in q. For exact costs the slope is the alternating sum of their cost differences divided by the number of trials. A zero slope makes this difference identifiable even when the table itself is unknown.

For each circuit and scenario, subtract every competitor's mean from its mean. Include zero. For interval costs use the upper endpoint of the chosen cost and the lower endpoint of the other cost at each cell. These bounds are sharp for independent intervals because the counts are nonnegative. A scenario is always paired. Never subtract an optimistic competitor at one process corner from a pessimistic choice at another. If uncertain costs share parameters, list matched scenarios or supply a carefully justified outer approximation.

The maximum of the resulting lines is the worst loss of the action at q. A convex piecewise-linear function attains its maximum on an interval at an endpoint. Below a chosen budget its acceptable integer counts form a single interval, possibly empty. A fixed circuit is certified when its interval covers every feasible q.

## Decide whether to count

For a given loss budget, find the **closest** two feasible integers i and j for which no one circuit is acceptable at both. Call their distance d. If no pair exists, the two endpoints have a common circuit and that circuit works everywhere. If d is zero, even one exact table can defeat every choice under the permitted cost uncertainty. Further counting cannot solve that problem.

To find the closest pair, consider the intervals whose left ends do not exceed i. Let H be the furthest right endpoint among them. The first conflicting j is the larger of i and H+1, if it is still feasible. With no qualifying interval it is i itself. H is constant until the next left endpoint. Over each such stretch the minimum distance occurs at the right edge. This gives a finite scan even for trillions of trials. The checker also tests starts of uncovered stretches to return the earliest witness when distances tie.

Now choose a subset of labels and count each matching trial once. This is one binary event predicate followed by an integer counter. Its reading before error is an offset plus g times q, where g is the number of selected even labels minus the number of selected odd labels. Allow any integer error of magnitude at most e in that total.

**A counter works for every report exactly when |g| d > 2e**, provided d exists and is positive. For necessity, the closest opposing counts otherwise have overlapping integer report intervals, so a common reading makes one of the two decisions fail. For sufficiency, the counts compatible with any reading form an integer interval whose endpoints differ by less than d. At least one circuit is acceptable at both endpoints. Its acceptable interval covers every interior value too. This argument works for any finite number of alternatives, including a third choice which wins at neither endpoint but meets the budget at both.

The maximum absolute gain is half the number of possible labels. Parity realizes it. The smallest sufficient gain is floor(2e/d)+1. Every counter needs at least that many selected labels. Remove minority-parity labels and any surplus from a feasible set. This cannot increase its count on any table. For a fixed sign all remaining counts increase toward the same endpoint. Selecting the least frequent required labels at that endpoint therefore minimizes worst-case increments. Compare the two signs. This is an optimum for a single unweighted, error-bounded counter. Gate area, comparator delay, classification error at each event, multiple counters and coded multi-level readout are different objectives.

For a gain magnitude m, the largest compatible count separation is floor(2e/m). The checker obtains the minimum achievable worst loss by searching budgets against the interval test. All line coefficients are rational. Their common denominator places every possible regret on one exact integer grid. Binary search on this grid is finite. The best possible error-tolerant counter and the least expensive counter meeting the requested budget can have different worst losses. Both are reported.

## Bring another circuit

```sh
program=output/replication/silicon-verdict-activity.pyz
python3 -IB "$program" --request > example.json
python3 -IB "$program" --input example.json --json > answer.json
python3 -IB "$program" --input example.json --verify answer.json
python3 -IB "$program" --input example.json --rtl > count.v
```

Use new output names. The RTL accepts preclassified trial tags and a valid signal. It counts equal-weight accepted events after a synchronous reset, saturates, and flags overflow. It has no voltage or timing sensor. The caller must supply the registered enrollment and event tags and reject any overflow.

Here is a complete two-bit example. The first two entries in the margin object specify the counts after omitting the second bit.

```json
{
  "schema": "sv-menu-v1",
  "margins": {"0*": 3, "1*": 3, "*0": 3, "*1": 3},
  "regret_budget": "1/2",
  "counter_error": 0,
  "scenarios": {
    "model": {
      "A": {"00": 2, "01": 0, "10": 0, "11": 2},
      "B": {"00": 0, "01": 2, "10": 2, "11": 0}
    }
  }
}
```

Here q can be any integer from 0 to 3. A and B exchange order between 1 and 2. Counting just 00 is enough. Costs may be integers, exact quoted decimals, fractions, or ordered pairs of such values describing inclusive bounds. Use one consistent unit. All models must name the same choices and every binary label. Add a `reading` object with `events`, `count` and `error` to incorporate an existing count. A new count error applies only to the next recommended counter. The reader supports 2 to 12 binary labels and scales in the size of the input table. The exact solver does not infer a stochastic error model.

## How to check the claim

[Test the completions](test_decision.py) against all 12,869 nonempty binary three-way tables with up to eight trials, including zero cells. [Test the menu](test_menu.py) against brute enumeration of complete count tables, binary event predicates, noisy observations and responses. The tests include multiple matched scenarios and enrollments exceeding 10²⁴. The limits above follow from the interval argument. Testing small cases is a separate implementation check.
