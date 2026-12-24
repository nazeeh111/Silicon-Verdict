# When the test input changes the arrival

The [new test inputs](../../../bench/carrytile/targets/) made all eight nominated register observations sensitive to a particular retained-bit fault in gate simulation. The same eight destinations showed less than 1 ps change each at the typical transistor model. **A different bit moved by almost 9 ps.** Reporting only the nominations would have hidden it.

[Original question](https://github.com/nazeeh111/Silicon-Verdict/blob/65b3e5bae51c8bfe2474a596ef22b86eb9cc7caa/characterization/transient/preload_exchange/plan.md) · [Modular follow-up](../../../bench/carrytile/targets/plan.md) · [All results](outcomes.json) · [Independent decimal reader](independent.py) · [Recovery record](recovery.md)

These are **transistor simulations of an isolated arithmetic branch**. The operand sources are held constant and the common branch falls in 50 ps from an ideal driver. We measure its midpoint to the last correct half-supply crossing of a destination D pin. The circuit retains the routed distributed RC network, the cells that feed the top three D pins in both lanes, coupling within the cut and lumped loads outside. The clock and launch and capture registers are absent. The result supports no claim about manufactured timing, successful capture or energy.

The [masked-input follow-up](side_input/) tested that extra bit directly. It found most of the change at the next gate and records which predictions failed.

## What was predicted

The first registration predicted that changing from the original inputs to the byte-distance inputs would shift all eight typical-view nominations by less than 5 ps. All eight passed the registered rule. Their largest interpolated change was 24 fs in magnitude. The two-step sensitivity allowance raised the maximum to 29 fs. Both numbers are smaller than the 2 ps step ceiling. They describe a computation with a particular interpolation rule. We cannot use them as evidence of femtosecond physical resolution.

The second plan specified the same electrical test for the modular input policy, without predicting the outcome. Both use the same two falling-carry classes, with 31 and 32 low propagate bits, in both physical placements. We keep the same two physical destinations per class and placement across all three library views. The slow and fast views are checks of model sensitivity. No die population is sampled.

All changes below are in **femtoseconds**. A negative change means an earlier crossing. The gap is Direct minus Neural at the two fixed endpoints. Each range uses the finer grid. The middle two columns give the maximum change in the paired difference after refinement and the maximum absolute shift with its sensitivity allowance. The final column counts out-of-band changes among **all six recorded endpoints** on the four placement and input combinations per view. The eight nominations are included in those 24.

| Change | View | Eight nominated shifts | Grid change | With allowance | Change in gap | Outside 5 ps |
|---|---|---:|---:|---:|---:|---:|
| Byte − original | TT | −24 to 3 | 1 | 29 | −27 to −4 | 0/24 |
| Byte − original | FF | −13 to 4 | 1 | 19 | −14 to 2 | 0/24 |
| Byte − original | SS | −37 to 5 | 1 | 42 | −41 to −11 | 0/24 |
| Modular − original | TT | −249 to 746 | 6 | 753 | −286 to 948 | 2/24 |
| Modular − original | FF | −146 to 467 | 3 | 476 | −186 to 585 | 2/24 |
| Modular − original | SS | −435 to 1241 | 3 | 1246 | −489 to 1589 | 2/24 |
| Modular − byte | TT | −252 to 744 | 6 | 751 | −264 to 952 | 2/24 |
| Modular − byte | FF | −148 to 468 | 4 | 477 | −173 to 583 | 2/24 |
| Modular − byte | SS | −440 to 1238 | 2 | 1243 | −460 to 1600 | 2/24 |

For paired shifts `d4` and `d2` at the 4 and 2 ps ceilings the upper diagnostic is `abs(d2) + 2 abs(d2 − d4) + 5` fs. The last term accounts for rounding. The check also requires a single threshold crossing in each trace. This is a sensitivity test, without a probabilistic interpretation.

## Which observation changes the conclusion?

* **Changing operands.** Both modular contrasts had six out-of-band readings, all on Neural bit 29 in the swapped layout. Relative to original, the 31 and 32 cases crossed earlier respectively by 8.899 and 8.902 ps at typical, 6.095 and 6.097 ps at fast, and 14.295 and 14.300 ps at slow. These six comparisons share a physical endpoint. The affected bit lay outside both the frozen nominations and the corner-specific ones. The other 66 of 72 endpoint comparisons were inside the band. This is an exploratory observation from a deliberately selected panel.
* **Changing endpoints.** For the swapped layout with 31 low ones in the slow view, the fixed pair was Direct 29 and Neural 31. The modular input gave a gap of −1.050 ps with a sampled difference interval of −2 to +2 ps. Replacing Neural 31 by the corner-specific Neural 30 gives +37.245 ps in the *same trace*. The static score uses that latter pair with a larger circuit boundary. Its +13.756 ps gap falls inside the earlier ±50 ps tie rule. The negative fixed-pair interpolation alone does not establish an order reversal. The [two finer settings](resolution/) put Direct first at nominal load, with a sample gap from −1.5 to −0.5 ps. Neural 31 crossed first at reduced boundary load. Neural 30 crossed first throughout.

## Reproduction and source data

The twelve archives contain 72 trials and 469,056 time rows. Each row carries the branch voltage and six D voltages. The binary floating-point reader and a separate 46-digit decimal reader agreed on all 432 rounded endpoint records. Every endpoint crossed once. The solver reported successful true-gmin recovery after failed dynamic gmin stepping in 39 trials. Startup flags and rows remain visible by policy. For the 24 modular trials the full startup logs are also retained. Five control archives are replacements for [expired originals](recovery.md). Each replacement matched its saved summary, and none counts as an extra trial.

| Placement | View | Original and byte traces | Modular traces | DC recovery |
|---|---|---|---|---:|
| First | TT | [50707020512](https://github.com/nazeeh111/Silicon-Verdict/tree/17a1c23d51834d659d13aae5a51238818b28e8a3/audit/transient/reports) | [51587843027](https://github.com/nazeeh111/Silicon-Verdict/tree/9b2c31dda0e94a2507d866360112a946221aeae0/audit/transient/reports) | 6/12 |
| Swapped | TT | [51586913203](https://github.com/nazeeh111/Silicon-Verdict/tree/e90707877bfce6766ade075a8cccb74dd4905e2b/audit/transient/reports) | [51587849693](https://github.com/nazeeh111/Silicon-Verdict/tree/64d874d49e5b3ca47dee191c5e3cf4d4da885e1d/audit/transient/reports) | 10/12 |
| First | FF | [51586921421](https://github.com/nazeeh111/Silicon-Verdict/tree/442feb08ceff0d9244ba570581a5f25b643233b5/audit/transient/reports) | [51587858556](https://github.com/nazeeh111/Silicon-Verdict/tree/181c73767c86985d6e9702a81495e81733422418/audit/transient/reports) | 5/12 |
| Swapped | FF | [51586928543](https://github.com/nazeeh111/Silicon-Verdict/tree/e1f4537e85400e519d16d053c3d2a2cedc9985e3/audit/transient/reports) | [51587865794](https://github.com/nazeeh111/Silicon-Verdict/tree/d39cfe0c7657b02eceb1b53c5542a2652f9a4690/audit/transient/reports) | 10/12 |
| First | SS | [51586942554](https://github.com/nazeeh111/Silicon-Verdict/tree/4073b37c4a7c2b23b972de029320c8d0b7eb4068/audit/transient/reports) | [51587875016](https://github.com/nazeeh111/Silicon-Verdict/tree/b03a05bbe35f89a2a6e9233a77a4a0f5cdca71ef/audit/transient/reports) | 0/12 |
| Swapped | SS | [51586957483](https://github.com/nazeeh111/Silicon-Verdict/tree/d909f3f58a7f7f2db02d7f8a824b1bc6a3800032/audit/transient/reports) | [51587882168](https://github.com/nazeeh111/Silicon-Verdict/tree/e3b8b66ffdc641d4f68f2e9d583c49d1ea092852/audit/transient/reports) | 8/12 |

Run the following from the repository root. The default verifies the small records, their hashes and both paired readers. The last command reconstructs the input decks, checks calibration and reads the raw archived samples. Omit `--fetch` if all referenced Git commits and libraries are already present.

~~~sh
python3 -Bm characterization.transient.preload_exchange.panel
python3 -Bm characterization.transient.preload_exchange.panel --csv > endpoints.csv
python3 -Bm characterization.transient.preload_exchange.panel --json > comparisons.json
python3 -Bm characterization.transient.preload_exchange.panel --raw --fetch
~~~

The exports retain both endpoint definitions, the actual layout, signs, time brackets and solver status. Rows from different gates, corners, policies, timesteps and placements share inputs and circuit elements. No confidence intervals or estimates of yield follow from counting them.
