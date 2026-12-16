# Will a correction change a decision?

The [preparation plan](plan.md) and [first freeze](https://github.com/nazeeh111/Silicon-Verdict/commit/bc22d2a19210d035d9024809973443dbc499282b) describe the 32 new filters, five programs per filter and two samples. The [preparation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49788563171) produced [483 archived records](https://github.com/nazeeh111/Silicon-Verdict/tree/d118b3bb130ce83f20fdcfbecb63fe28774db3a5/audit/representation/records). All FPGA numbers are routing estimates for iCE40. All IHP numbers are software estimates. No board or chip was measured.

[Explore every layout](https://nazeeh111.github.io/Silicon-Verdict/representation/) · [Check the archived reports](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49848342745)

## What the recovered reports say

The [reader failed after routing](recovery.md). The original primary result stays withheld. All 1,280 original reports passed separate recovery checks and qualified for diagnostic analysis. A clean repetition at [cf29318f](https://github.com/nazeeh111/Silicon-Verdict/commit/cf29318f84a1eb77f5c043712f45d562d4ddea8c) matched the parsed fields of all 1,280. No raw envelope was byte-identical. Both copies and all eight original failures remain available through the receipts. These comparisons use the first observations only.

**The correction made no difference to the choice.** On 24 reference tasks the common choice minimized the maximum required period on 22. The two misses cost Fold 28.341 ps on 101A + 115B and Binary 93.777 ps on 101A + 105B. On eight separately selected stress tasks the choice attained the minimum each time. The comparison concerns exact decisions on a finite menu, including ties. Its all-zero paired interval reflects identical selections. It says nothing about true delay error or a future function.

| Selection rule | Reference mean excess | Worst excess | Minima in 24 |
| --- | ---: | ---: | ---: |
| Ideal or Calibrated | 0.248% | 4.652% | 22 |
| Median FPGA route | 2.255% | 13.300% | 17 |
| Shortest mapped depth | 6.241% | 18.073% | 6 |
| Shortest unit-delay simulation | 6.174% | 26.505% | 7 |
| Signed alone | 4.160% | 12.301% | 7 |
| Fold alone | 4.482% | 28.760% | 14 |
| Signed with Fold | 0.929% | 12.174% | 20 |
| Signed with Split | 2.680% | 9.427% | 10 |
| Split with Fold | 0.864% | 7.329% | 17 |

Split with Fold has the smallest mean among ten pairs on these data. Treat its selection from the table as retrospective. See the [full 20-rule table](records/recovered/results.json) and [per-function decisions](records/recovered/task-results.json). Each single program needs one mapping, a pair uses two and the general selectors inspect five. In every case the reference optimum uses all five.

## What changed when only the text changed?

Across the reference sample there were 240 program-by-side comparisons. The fixed name permutation altered the typical period in every case. It decreased 118 periods and increased 122. The largest shift was an 88.083 ps reduction for Split on 101A + 123B with inputs on the left. Changing cell order alone left every parsed routed field unchanged with either set of names. In the stress set all 80 name changes affected the period and all order-only comparisons matched.

At least one pair reversed order across the eight contexts on nine reference tasks. Holding the edge fixed isolates eight name-induced pair reversals on seven tasks. Three changed the leading program from Signed to Fold. In the stress set four of eight tasks had any reversal and one changed its leader under a fixed-side renaming. These counts use equal labels and contexts. They do not estimate frequencies for random names, independent wafers or process variation.

[Maris Stella Labs on names and order](https://marisstella.app/writing/verified-dse-openroad-names-not-order/) and [its search experiment](https://marisstella.app/writing/verified-dse-naming-noise-ladder-edge/) report related observations on SKY130. We compare five formally equivalent programs on IHP, cross the two changes with the input edge and preserve both first runs and repeats. There is no claim of priority for naming sensitivity.

### What if the choices do not share a layout?

In a [post hoc check](records/recovered/decomposition.json) give each reported period an independent error of at most 25 ps. Two programs have a guaranteed ordering in a finite set only when all differences exceed 50 ps in the same direction. Out of 240 reference method pairs, 201 satisfy this condition if both programs must use the same side and representation category. Requiring only the same side leaves 200. Requiring only the same representation category leaves 189. Independent choices of side and representation leave 187. These are arithmetic bounds on the stated figures. The error radius is hypothetical.

### Four attempts on the left, one unchanged choice on the right

Compared with the original Signed layout on the same side, a search among four presentations of Signed saved 0.162% on average on the left and 0.172% on the right. Choosing from the original Signed, Split, Direct and Fold saved 3.661% and 3.974%. Substituting Binary for Fold gave 1.423% and 1.458%. Each strategy used four left routes. The first required one mapping and each arithmetic search four. The right-side transfer lost to the Signed reference on one task for each of the Signed-only and Fold-inclusive policies. The mean hides those losses.

The [new study](../cutoff/plan.md) uses these recovered data for development only. Its 88 new functions are disjoint from both groups.

## Decision recorded before any ASIC placement

The [issued predictions](records/forecast.json) already resolve one part of the question. The estimator trained on 480 older implementations picks **the same program as Ideal on all 32 functions**. A strict improvement on a complete cohort is therefore impossible, regardless of the routed periods. The two rules must have exactly equal paired loss on any common set of eligible functions, including any complete-case diagnostic. This does not establish equality of the delay predictions themselves. We keep the estimator, primary endpoint and all choices fixed.

| Choice under both rules | Signed | Split | Direct | Binary | Fold |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference sample | 6 | 3 | 0 | 1 | 14 |
| Stress sample | 5 | 1 | 1 | 0 | 1 |

Whether any of those choices is good and how often the order changes across serializations still requires the actual routed panel. All four serializations must have separate proof records. Each orientation must pass the extraction, geometry, endpoint, proof and timing checks. Each failed stage stays identifiable. Never fill a missing result from an equivalent program or another seed.

## Reproduce the two freezes

From a clean checkout with Git and Python 3.12, run the following from the repository root. Only the last line fetches an additional public Git object. For offline use with the full bundle, substitute `--raw` for `--fetch`.

```sh
python3 benchmark/representation/lock.py
python3 benchmark/representation/route_lock.py
python3 benchmark/representation/frame.py --exhaustive
python3 benchmark/representation/test_frame.py -v
python3 benchmark/representation/test_scoreboard.py -v
python3 benchmark/representation/fixture.py verify
python3 benchmark/representation/evidence.py map --fetch
```

The [second lock](routing-inputs.json) binds the original choice table, the job registration, map, receipt and scoring code. The score counts paired decisions on tasks. Changing a single electrical flag can withhold an entire cohort. The tests cover that case, the strict 50 ps separation boundary, adverse transfer to the right and ties. The embedded metadata retain an explicit fabrication hold.

## Recover and independently replay the diagnostic

From the full bundle the following commands work offline. Use `--fetch` in place of `--raw` on a checkout without the archive branches. Both commands verify the existing tables. Neither starts new layout runs.

```sh
python3 benchmark/representation/recovery.py --raw
python3 benchmark/representation/repeats.py --raw
python3 benchmark/representation/test_recovery.py -v
python3 benchmark/representation/test_recovery.py --raw
python3 benchmark/representation/test_repeats.py -v
python3 benchmark/representation/independent.py
python3 benchmark/representation/decompose.py
```

For a quick readback from a source ZIP, run the first two commands without options and omit the separate raw collision test. The [independent checker](independent.py) uses the standard library and no experiment modules. It reconstructs the regression normal equations through pair differences, all five mapped choices, the ten paired choices, endpoint gates and regret measurements. It checks both sides of each matched comparison. Raw proof and parasitic checks are separate.
