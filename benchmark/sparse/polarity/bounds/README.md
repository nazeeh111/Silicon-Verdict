# How much shared timing error changes a choice?

**Later evidence.** The [separate 37-task test](../consensus/) confirmed all previously unresolved menus. The contrast certificates here use the original observations and remain unchanged.

**Filter has a fragile lead across the 64 signed tasks.** Choosing with the filter correction instead of the fastest mapped implementation saved a total of 32.223 ps on four switches. Under independently bounded timing errors, 3.2223 ps per entry is enough for a tie. A permanent offset on each of two alternating channels requires 14.820 ps per channel for the first tie. These are different assumptions on the same static timing tables. No evidence here selects an error model for real instruments.

[Locked observations](https://github.com/nazeeh111/Silicon-Verdict/commit/7865f2a66a60226e6a6080eeb882904d3d21e207) · [Initial 16](../) · [Remaining 48](../remaining/) · [Exact report](summary.json) · [Solver](model.py) · [Proof checker](check.py) · [Independent replay](reference.py)

## A decision, a loss and an error budget

We fixed the choices before placement. Every source has one required period in each of six settings, crossing three corners and two pin assignments. Its loss is its largest shortfall from the fastest source in the same setting. The comparison is mapped loss minus the alternative's loss. Positive values favor the alternative. Recompute the minima and both losses on the **same** perturbed table.

Each entry has a group label. Add a single error to all entries with that label. One interval constrains each error. The solver permits crossed assignments and unequal, asymmetric bounds. The study below uses symmetric intervals from $-r$ to $+r$ and keeps qualification fixed. It uses 27 complete menus. Fourteen changes of source across the four comparisons account for all paired differences. The other 37 tasks were skipped because the choices coincide. Their electrical eligibility and absolute performance remain unknown.

[One bias per method across all tasks](permanent.md) is a different assumption from reassigning the error on each new task. The first possible tie for Filter moves from 3.2223 to 4.027875 ps. Both analyses use the same pre-placement choices.

This sensitivity study follows the timing results. The channel schedule is a numerical experiment, with no claim about physical offsets, their probabilities, or manufacturing readiness.

### Combined results

The reported savings are totals in ps. The first tie is the smallest error radius that permits zero total savings. It is unchanged if totals are divided by the same positive number of eligible tasks.

| Correction | Switches | Nominal saving | First tie, separate entries | First tie, one error per source within each task | First tie, two channels held across tasks |
|---|---:|---:|---:|---:|---:|
| Arithmetic | 7 | −365.706 | 17.71405 | 18.72456 | None |
| Filter | 4 | 32.223 | 3.22230 | 3.22230 | 14.820 |
| Pooled | 3 | 108.457 | 10.68158 | 10.84570 | None |
| Agreement | 0 | 0 | 0 | 0 | 0 |

“None” means zero is unreachable on this one-dimensional difference curve even if the algebraic model is extended without a bound. It does not mean arbitrary errors are harmless. Agreement always tied, so the original claim of strict improvement failed.

### What the uncertainty assumptions allow

At radius 10 ps, total savings in ps fall in the following closed intervals. A negative endpoint permits picking a worse implementation. An interval containing zero cannot resolve the direction.

| Assumption | Arithmetic | Filter | Pooled |
|---|---:|---:|---:|
| Independent error per source and setting | [−565.706, −162.117] | [−72.806, 126.289] | [8.179, 192.796] |
| One offset per source within each task | [−550.511, −168.937] | [−72.528, 126.289] | [8.457, 192.796] |
| Two alternating channels, reset per task | [−412.197, −329.443] | [1.950, 62.114] | [107.683, 128.457] |
| Two alternating channels, held for all tasks | [−385.328, −357.404] | [19.280, 38.3125] | [107.683, 128.457] |

The first two rows use separate boxes for different tasks. For instance, CSA on two different tasks may have two different offsets even when the six settings within each task share one. The timing data alone cannot identify this dependence.

The persistent two-channel assignment uses the parity of the zero-based source index in the frozen menu on the left. Reverse it on the right. Reuse each channel at all three corners. Only the difference $d$ of the two channel errors matters. A bound of $r$ per channel allows $-2r\le d\le 2r$. Each loss is a maximum of at most three lines with slopes $-1,0,1$. For the shared bias we evaluate the *total* on the union of their breakpoints and the interval ends. With recalibration between tasks the individual extrema can occur separately. A single offset common to all readings in a setting cancels exactly.

[The machine report](summary.json) gives the original and follow-up cohorts separately, exact rational femtoseconds, and additional models for side, corner and identical maps. Pooled's apparent advantage is driven by two tasks in the follow-up. No improvement was demonstrated on physical hardware.

## Run a new comparison

Use Python 3.12 or newer. The following commands run offline in the repository root. The calibration example `p4v3.json` contains the ten archived candidate rows for one of the changes. It compares Digits to Weave with the hypothetical alternating calibration offsets above.

~~~sh
tool=benchmark.sparse.polarity.bounds
dir=benchmark/sparse/polarity/bounds
python3 -B -m "$tool.cli" "$dir/crossing.json" --verify "$dir/crossing.proof.json"
mkdir -p build
proof=$(mktemp build/p4v3-proof.XXXXXX)
python3 -B -m "$tool.cli" "$dir/p4v3.json" > "$proof"
python3 -B -m "$tool.cli" "$dir/p4v3.json" --verify "$proof"
~~~

The second comparison gives [88501, 88501] fs. To use your own input, follow the [two-setting example](crossing.json). Name the two fixed choices as `first` and `second`. Supply a rectangular table `period_fs` with positive integer periods, a parallel table `groups` of labels, and a dictionary `error_fs` mapping each label to two inclusive limits in femtoseconds. Limits can be integers or reduced fractions in strings. Keep every candidate that can affect a minimum. Comparing only two candidates can [reverse the decision](../remaining/#why-route-the-whole-menu-on-a-changed-task).

The proof contains bounds on loss(first) minus loss(second), one attaining assignment in each direction, and the inequalities that rule out more extreme values. The verifier binds the original input bytes and checks every comparison using exact arithmetic. Its verification branch has no solver dependency.

### Why a box vertex can miss an extremum

In [the synthetic example](crossing.json), A incurs loss 10. B incurs the larger of $1+x$ and $2-x$, where $0\le x\le1$. The difference is 8 at both ends. At $x=1/2$ it reaches 8.5. This can happen when a calibration label occurs on opposite sides of different comparisons.

## Verification

~~~sh
python3 -Bu -m benchmark.sparse.polarity.bounds.sensitivity
python3 -Bu -m benchmark.sparse.polarity.bounds.reference
python3 -Bu -m unittest -v benchmark.sparse.polarity.bounds.test_model benchmark.sparse.polarity.bounds.test_cli
~~~

The first program checks an attaining assignment and a matching upper bound for each solved comparison. The independent replay uses the earlier [comparison-by-comparison certificates](../../fir/certificate.py) for product groups. It reconstructs alternating-channel curves directly from the timings, checks the breakpoints, and checks the two constant tails. The tests include corrupted proofs, nonphysical evidence labels, an interior optimum and 70 small independently enumerated grids.

With Z3 on the path, run `python3 -Bu -m benchmark.sparse.polarity.bounds.smt` for a separate exact real-arithmetic challenge. For each of 97 artificial cases and 56 study scenarios it asks whether either endpoint is attainable and whether a strictly more extreme value exists on either side. The 56 study scenarios contain 48 distinct problems. Filter and Pooled made the same switches on two tasks, each tested with four error specifications. The 612 checks include those repeats and exercise the loss definition directly without the path method. This cross-check does not measure calibration accuracy.

See [the derivation](method.md) for the scope, optimality argument and complexity.
