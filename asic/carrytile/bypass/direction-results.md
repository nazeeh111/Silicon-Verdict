# Three missing carry classes accounted for five eighths of the inputs

[Registered question](https://github.com/nazeeh111/Silicon-Verdict/blob/133c8425bd6ede216c2803023e68fa4d97a85108/asic/carrytile/bypass/directions.md) · [All 12,288 paths](records/directions/) · [Exact distributions](records/directions/population.json) · [Class table](records/directions/classes.csv) · [Independent arithmetic](test_direction_stats.py)

One routed adder comparison changed sign twice when we asked OpenSTA for
both ending directions at every output. The original matched layout at
the typical library corner is the clearest example. Negative Direct minus
Neural favors Direct. All estimates below are in ps.

| Computation on this layout | Input mass | Mean gap |
|---|---:|---:|
| Earlier model on the inputs it could score | 37.5% | −73.464 |
| Both ending directions on those same inputs | 37.5% | +69.096 |
| Both directions on the remaining inputs | 62.5% | −308.238 |
| Both directions on the full population | 100% | −166.738 |

The first change is +142.560 ps. The second is −235.833 ps. Their net
effect is −93.274 ps before display rounding. The two changes would
be hard to see from the first and last rows alone. All 1,536 earlier
arithmetic endpoint results reproduced exactly. Every unsplit score was
the maximum of the two new directed scores, with its original polarity
still available. No route changed between these queries.

## Where the mass came from

Let k be the number of low ones of A XOR Q. Let c denote the initial
carry. Each class fixes which sum bits change when that carry toggles.
The original query returned one latest path to each endpoint per launch
direction. The endpoint's transition can be incompatible with the actual
sum. Asking separately for rising and falling paths makes all 66 classes
rankable for every layout and corner in this experiment.

In the original matched layout the newly rankable classes at typical
were (c, k) = (0, 0), (1, 0) and (0, 1). They cover one quarter, one
quarter and one eighth of uniform inputs. Their gaps are −352.969,
−307.900 and −219.451 ps, respectively. Among inputs already rankable,
16.968% changed winner with both margins strictly above 50 ps.
For example (1, 2) changed from −251.198 to +204.814 ps. A previously
incompatible maximum can hide an alternative path that outranks the
best compatible endpoint. Both lane scores are nondecreasing on the
earlier support. Their difference can move either way.

## The whole primary panel

Each line uses one physical design and one typical-corner static timing
model. Original and exchanged refer to lane order. Tagged uses a shared
broadcast and matched permits separate lane polarities. The middle
column holds the input set fixed. Recovered denotes the newly eligible
inputs alone. Strict is the fraction of old eligible inputs switching
winner with both margins above 50 ps.

| Layout | Earlier | Same inputs | Recovered | All | Strict |
|---|---:|---:|---:|---:|---:|
| Original tagged | +42.707 | +24.162 | −154.305 | −76.226 | 2.010% |
| Original matched | −73.464 | +69.096 | −308.238 | −166.738 | 16.968% |
| Exchanged tagged | +3.329 | +13.877 | +14.224 | +14.115 | 8.130% |
| Exchanged matched | −316.876 | −252.017 | −376.201 | −329.632 | 0.392% |

At the fast and slow corners the original matched layout also goes
negative, positive, negative in the earlier, same and all columns. The
same-input positive gap at fast is only +46.372 ps. The three models
share one placement. There is no inference about die-to-die variation.

## Which experiment is being averaged?

Give each carry class equal weight on the original matched layout and
the mean becomes +113.920 ps. Require both selected writes to change
the stored bits and the uniform mean becomes −214.076 ps. The maximum
across all bits and polarities for each method gives a gap of +99.668 ps.
Those maxima can use different inputs. They did not move in this test.
A peak period, an average over deliberately balanced carry classes, a
natural distribution and an observable subset answer different questions.

Neural wins all four typical comparisons of unconditional maxima.
The exact and visible columns below charge that fixed choice the
excess over the faster **per-input** score. An implementation making
one decision for all operands cannot achieve that per-input oracle.
For example Neural costs 233.981 ps relative to this oracle in the
original matched layout. Choosing Direct throughout would still cost
67.244 ps. The difference is 166.738 ps using unrounded scores.

| Layout | Exact | Visible | 4,096 inputs | Visible sample | Reweighted sample |
|---|---:|---:|---:|---:|---:|
| Original tagged | 124.230 | 129.169 | 124.120 | 128.104 | 123.254 |
| Original matched | 233.981 | 262.672 | 232.765 | 263.013 | 234.331 |
| Exchanged tagged | 14.529 | 8.941 | 14.058 | 8.252 | 13.590 |
| Exchanged matched | 330.397 | 344.222 | 330.632 | 345.192 | 331.599 |

The 4,096 triples are the original [unfiltered stream](population.md).
The visible counts in row order are 1,933, 1,510, 1,648 and 1,695.
Weight a visible trial by two for coincident target bits and four for
distinct targets. This restores all exact class-constant means. It does
not guarantee an improvement for an individual sample. It cannot turn
a model of bit transitions into the measured rate of hardware failures.

## Reproduce

~~~sh
python3 -Bu -m asic.carrytile.bypass.direction_audit
python3 -Bu -m asic.carrytile.bypass.direction_stats
python3 -B -m unittest -v asic.carrytile.bypass.test_directional asic.carrytile.bypass.test_direction_audit asic.carrytile.bypass.test_direction_stats
~~~

These commands work offline. Independent checks use ordinary integer
addition to reselect both targets for 49,152 layout, corner and input
combinations. All three nonzero settings produced identical arithmetic
reports to setting zero for each layout and corner. This supports the
settled-control comparison in the [stopped-clock protocol](../../../bench/carrytile/selector.md).
The arm, trial and forecast identities there have not changed.

A matching endpoint direction is necessary for the reported path to
explain an input. Internal logical sensitization, side-input stability,
switching order and measurement resolution remain separate limitations.
This experiment uses previously routed designs. **HOLD** for fabrication
and hardware.
