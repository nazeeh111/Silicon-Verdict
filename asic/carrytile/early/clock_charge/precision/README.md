# What does one more clock wire buy?

At a tolerance of 0.01 fF, **every eight-wire choice permits zero** in the Direct 112 model. One nine-wire choice rules it out. Keep the [eight marked wires](../clock-map.svg) and add `clknet_3_0_0_clk`. The best common error limit rises from about 0.00058048 to 0.03117102 fF. The ratio is **53.70**. On the other five comparisons it ranges from 1.35 to 4.03.

[Explore the routed wires](https://nazeeh111.github.io/Silicon-Verdict/wires/) · [Paper and LaTeX source](../../../../../paper/observations/) · [Download the offline kit](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-wires.pyz) · [Check the derivation](method.md) · [Inspect the 167 evaluated sets](thresholds.csv) · [See where the wires run](../routes.csv)

These are retrospective results in four isolated, routed capacitor models. A reading is the **difference in modeled charge per unit clock step** between two extractions of the same wire. One femtofarad (fF) is 10⁻¹⁵ coulomb per volt. The limit bounds each reading's absolute departure from its own quiet reference. It is a bound on a difference, even if obtaining that difference would require two measurements.

The result identifies the sign of a sum over the clock tree. It gives no measurement of delay, power, energy or instrument precision. No probe was added, no board was operated and there are no fabricated results. **Fabrication remains on hold.**

## Try losing one wire

Open the [Direct 112 loss experiment](https://nazeeh111.github.io/Silicon-Verdict/wires/#model=direct112&error=0.01&view=loss&wire=clknet_3_0_0_clk). Select a route on the map or use its named button. At 0.01 fF no single loss is safe. Change the error to zero and only the added wire can be lost. Use [Neural 108 with a reserve](https://nazeeh111.github.io/Silicon-Verdict/wires/#model=neural108&error=0.01&view=reserve&wire=clknet_5_24__leaf_clk) to compare a five-site access plan with a four-site plan. The map uses DEF centerlines and updates the URL for each valid question. The page is self-contained.

**Save result** exports a local JSON file. From the repository root, run the following command with that file's name to recompute the selected set, outage responses and decision from exact fractions and the routed records.

~~~sh
python3 -B -m asic.carrytile.early.clock_charge.precision.check_view --file result.json
~~~

## Try a decision

Use Python 3.12 or later. The kit uses the standard library and runs locally without a checkout, installation or network access. It first rechecks the model tables, original minimum-set proofs, new certificates and displayed table. Use a downloaded copy from a trusted source.

~~~sh
python3 -IB silicon-verdict-wires.pyz --model direct112 --error-ff 0.01
~~~

The eight-wire row says `zero possible`. At least one allowed terminal assignment makes the total change exactly zero for each eight-wire set. The nine-wire row says `strict sign` and names a set that works. Different sets may have different counterexamples. The limits printed in brackets are rounded outwards. Decisions use exact fractions, and **equality permits zero**.

Run without options for all six comparisons. Add `--json` for machine-readable output or repeat `--without WIRE` to remove unavailable wires from a named comparison. For example, removing the input uses `--without clk`. The smaller catalog is complete for every positive limit. At the larger budget a proved screening cutoff eliminated most sets. If exclusions remove competitive sets, the program reports partial bounds. When those bounds cannot decide a query, it returns `unresolved`.

## What was optimized?

For each set, start with every selected difference at its quiet reference. Enlarge the allowed interval symmetrically by the same amount on each side. Stop when some allowed terminal assignment makes the tree difference zero. The best set pushes that first failure out as far as possible. Each row below compares the [minimum observation count](../) with one additional observation. The input counts as one wire when selected.

| Model argument | Wires | Best limit at smaller budget (fF) | Best limit with one more (fF) | Ratio |
|---|---:|---:|---:|---:|
| `direct112` | 8 → 9 | 0.000580480350 | 0.031171024856 | 53.70 |
| `direct108` | 4 → 5 | 0.072987759093 | 0.129928772849 | 1.78 |
| `neural112` | 2 → 3 | 0.181002199098 | 0.245133489976 | 1.35 |
| `neural108` | 3 → 4 | 0.058209788817 | 0.195680473858 | 3.36 |
| `neural108-first` † | 3 → 4 | 0.046331296352 | 0.186749133556 | 4.03 |
| `neural108-repair` † | 4 → 5 | 0.005134240561 | 0.009821392448 | 1.91 |

Limits are rounded down to twelve decimal places. Ratios use unrounded fractions. Direct and Neural identify the lane order. The number identifies the capture tap. The main comparisons use fill minus bare, with revised fill for Neural 108. † The last two compare initial fill against bare and revised fill against initial. The initial Neural 108 proposal retained a density marker. These two diagnostics share a layout with the revised comparison. Treat them as dependent checks.

For Direct 112, all 708,930,508 nine-wire sets enter the bound. A first screen leaves 809 candidates. A second leaves 59. The exact check finds a unique maximum. The [original eight-wire multiplier certificate](../proof.md) gave a conservative sufficient error allowance of 0.000516786 fF. This study locates the sharp boundary using both a guarantee below it and an explicit failure at it.

## Bring a new panel

Which of your available wires should you trust if some readings have larger uncertainty? Start with an example derived from the six sparsest individually ambiguous wires in the Neural 108 fill repair. The example targets just those six wires. It is separate from the whole-tree comparisons above. In a new directory, run

~~~sh
python3 -IB silicon-verdict-wires.pyz --example-panel > panel.json
python3 -IB silicon-verdict-wires.pyz --panel panel.json --budget 5 --error-ff 0.0002159
python3 -IB silicon-verdict-wires.pyz --panel panel.json --budget 5 --error-ff 0.0002159 --json > proof.json
python3 -IB silicon-verdict-wires.pyz --panel panel.json --check proof.json --error-ff 0.000216
~~~

Five readings guarantee the sign at 0.0002159 fF. At 0.000216 fF every choice of five admits zero. The last command checks the saved result against the original input bytes without importing the optimizer, then evaluates the new tolerance. The proof includes exact weights and possible terminal assignments. Review the contents before sharing a proof for a private model.

Here is a second, small example with signed coefficients and unequal allowances.

~~~json
{
  "schema": "sv-wire-panel-v1",
  "center_ff": "-1/2",
  "target_ff": [1, -1],
  "rows_ff": {"A": [-1, 0], "B": [0, 1], "C": [-1, 1]},
  "error_factors": {"C": 2}
}
~~~

- The quantity of interest is the center minus the dot product of the target vector with the unknown steps. A dot product sums matching entries multiplied together. Each step lies between −1 and +1. Every row uses the same ordered steps.
- A wire's departure in magnitude is the absolute dot product of its row and the steps. A positive error factor multiplies the shared tolerance. The default is one. In the second example C can deviate twice as far as A or B. The target can include wires outside the available pool.
- Use integers or quoted decimal and fraction strings. The reader rejects floating-point JSON numbers, repeated keys and unknown fields. The check binds the original file bytes, so reformatting the input requires a new proof.
- The optimizer targets small panels. Dependent rows, zero rows and either sign are allowed. Search can grow exponentially. A stopped search yields no conclusion. The [proof checker](panel.py) verifies coverage independently of the choice algorithm.

The reported tolerance assumes deviations centered at the quiet differences. A shifted observation, a common unknown bias, logic restrictions on the steps or a loaded measurement network can change the question. Apply the [model assumptions](../#model-and-limits) before interpreting any number.

## Prepare access before a single outage

The [access study](access.md) separates the wires you can reach from the readings you can take. In the revised Neural 108 comparison, access to four wires cannot guarantee the sign after an arbitrary single outage with three reads. Five suffice below the sharp error limit of approximately 0.017256698465 fF.

Run the integrated test on that five-wire pool in a fresh directory. The example keeps the target of the full 56-wire tree. It combines proportional columns into 189 shared step variables. This preserves the joint range of the target and all five readings exactly.

~~~sh
python3 -IB silicon-verdict-wires.pyz --example-access > access.json
python3 -IB silicon-verdict-wires.pyz --panel access.json --budget 3 --access 4
python3 -IB silicon-verdict-wires.pyz --panel access.json --budget 3 --access 5 --error-ff 0.01
python3 -IB silicon-verdict-wires.pyz --panel access.json --budget 3 --access 5 --error-ff 0.01 --json > plan.json
python3 -IB silicon-verdict-wires.pyz --panel access.json --budget 3 --access 5 --check plan.json --error-ff 0.02
~~~

The first plan with five accessible sites lists the wires to read after each possible single loss. At 0.02 fF, every permitted plan has a defeating outage. A zero bound means that even exact readings can leave the sign unresolved. With `--check`, an omitted budget or capacity is read from the saved proof. Specify both when checking a required operating point. The program verifies the old decision before answering a new query.

To try a dense matrix where the worst case really occurs, generate a panel with `--stress-panel 4`. It has nine strictly positive observation rows and their sum as the target. Eight accessible wires fail, even with exact readings. Nine allow four readings after any single loss, with a strict limit of 1/9 fF. This is a mathematical example. No layout or hardware implements it.

## Reproduce from source

From the repository root, use

~~~sh
mod=asic.carrytile.early.clock_charge.precision
python3 -B -m "$mod.cli" --model direct112 --error-ff 0.01
python3 -B -m "$mod.generate"
python3 -B -m "$mod.kit"
python3 -B -m "$mod.explorer"
node asic/carrytile/early/clock_charge/precision/check.cjs
node asic/carrytile/early/clock_charge/precision/check.cjs --lines | python3 -B -m "$mod.check_view" --lines
python3 -B -m unittest -v "$mod.test_precision" "$mod.test_panel" "$mod.test_cli" "$mod.test_access" "$mod.test_availability"
~~~

Generation compares exact fractions and sets against the archive. A different valid basis for the same limit is allowed. The kit check compares every byte of the distribution. For the powered netlist, extraction and DEF checks, follow the [layout replay](../#reproduce-the-checks). The kit starts at the compressed coefficient tables and cannot validate those physical abstractions.
