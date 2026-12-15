# Does the word result depend on pulse width?

## Status at design time

The [previous typical summaries](https://github.com/nazeeh111/Silicon-Verdict/commit/e9dbfb3374a148ef3a3923c53e2062335954c6de) are known. With two high pulses of width min(P/2, 1,000 ps), the Binary pair failed at 1,575 ps and passed at 1,700 ps. Skew failed at 1,700 ps and passed at 1,825 ps. At 1,700 ps both Binary bytes were 28 and both Skew bytes were 12. The four low-bit pairs were correct. Those adjacent intervals touch. A denser grid and a different width policy are follow-up tests chosen after seeing these outcomes. They cannot replace the original experiment. The full three-corner audit is ongoing. New circuit simulations in this folder have not been run at registration.

Use only the previous typical bank. The outcome is stored state under a transistor model. No experiment here identifies a manufactured threshold, a process distribution, a yield or a physical energy cost.

## Change one waveform parameter at matched spacings

Keep the exact historical carrier, stub 34, pad model, extracted core, 124 loaded registers, all coupling, command, controls, initial state, slew, clocks before the pair and two numerical settings of the [word study](../words/plan.md). The half-width arm uses high time min(P/2, 1,000 ps) on both final pulses. Fix both to 850 ps in the other arm. P is the spacing of the two external rising midpoints. The low gap is determined by P and high time. This comparison cannot distinguish the consequences of the first falling edge from the second or from the change in intervening low time. The clock at the macro can differ from the external stimulus. Report it as a response.

| Label | P in ps | Fixed high, ps | Half-width high, ps |
|---|---:|---:|---:|
| a | 1575 | 850 | 787.5, old a |
| b | 1640 | 850 | 820 |
| c | 1670 | 850 | 835 |
| shared | 1700 | 850, old b | 850, old b |
| d | 1730 | 850 | 865 |
| e | 1760 | 850 | 880 |
| f | 1825 | 850 | 912.5, old c |
| g | 5000 | 850, guard | 1000, prior guard |

Reuse the old a, b and c observations and the original half-width 5 ns guard. Count the common b waveform only once. Execute eleven new inputs (seven fixed, four half-width) at two settings each. This gives 22 precommitted decks. A, Q0, Q1 and the correct second result are 205, 2, 3 and 28. Keep 6.5 ns after the second external rise, including the guard. Use the original direct gmin startup and KLU settings, clock checks, solver tolerances and sampling rules. On the four new paired spacings the two input files in a setting may differ only on the pad line. Each new deck differs from its old short-probe parent only at the pad source and the transient stop time.

## Primary test specified before these eleven new inputs

**Prediction to challenge.** Binary returns two correct words and both Skew copies still miss the word at 1,670 and 1,730 ps under both width policies. At both spacings all four lanes must already have the two correct low bits. Apply the same checks to the common 1,700 ps point. These two new levels span 60 ps around a known disagreement. Requiring success on each side avoids reporting a single, specially selected success as a usable interval.

A passing prediction also requires complete qualified grids, both guards, a confirmed original typical comparison, and monotone full-byte passes in each of the four individual lanes separately for each arm. For each lane require at least one fail and one pass within 1,575–1,825 ps. Let F be the last observed failure of a given lane, and U its first observed pass. Under monotonicity define

- B = largest U among the four Binary lane and policy combinations.
- S = smallest F among the four Skew lane and policy combinations.
- Common residual = S − B − 50 ps. A strict positive value leaves room for a hypothetical independent ±25 ps allowance on either side.

Under the stated monotonicity assumption the common conservative open interval is (B + 25, S − 25), if nonempty. The primary prediction needs a positive residual and 1,700 strictly inside that interval. Report success or failure of the exact discrete checks separately. A missing result withholds the headline. A nonmonotone trace, an unbracketed lane or a nonpositive residual precludes the interval claim. Keep an observed counterexample even if another lane is censored. For the counterexample list only, a byte that agrees across both reads and both settings can contradict the discrete prediction even when another target byte is unresolved. Retain this partial evidence only if all preparation, clock, reference, sampling and numerical timing checks pass. Never infer single-lane behavior from the aggregate pair. The 5 ns guards are outside all threshold brackets. The allowance applies once per external separation (or equivalently per threshold along its specified width policy). Independent ±25 ps errors on each rising edge would require a different bound. This is an illustrative sensitivity, with no claim that a generator, fixture or die achieves it.

The conditional interval covers only the full-byte pass or failure for each lane. Low-bit success applies at the sampled points only. An untested Skew byte could change from 12 to 13 without passing the word test. On qualified, monotone and bracketed grids a discrete success at both new levels already implies a residual of at least 10 ps. The interval summarizes that same evidence.

## Controls and descriptive outcomes

Require a successful original typical study, the three prior solver controls at typical, all context hashes, dense waveform replay, ordered preparation, 28 reference bits, all 124 preloads and first states, independent sampling of each of four checkpoints at each bit, and two ordered and attributable local edges. At every new point check both settings. Keep the earlier 10 ps maximum change for separation, either high width or the low gap at the macro. Require no disagreement or ambiguity in the 32 compared final bits across reads or settings. Preserve other arithmetic errors. A stable wrong target word counts as a failure. The new fixed guard requires all bits correct under both settings. The old half-width guard uses the original coarser settings only. A missing, failed or invalid run stays in the inventory and suppresses an affected comparison. Do not replace levels, average clocks between policies or choose a solver after seeing results.

Also report the four bytes per arm and level, all local paired choices, policy-specific per-lane brackets, paired interval sensitivity and any observed disagreement across width policies on matching external levels. For a given pairing, the lane threshold difference Skew minus Binary lies between F(Skew) − U(Binary) and U(Skew) − F(Binary) under monotonicity. This is an identification interval for a simulation, without a sampling confidence level. Record the largest absolute change in the delivered rising-edge interval at matched settings. These points reuse a single circuit, correlated numerical models and a post-selected transition. Agreement across policies tests this perturbation only.
