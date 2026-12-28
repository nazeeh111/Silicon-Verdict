# What can change an adder decision?

**One routed block, two changes of winner.** The [adder study](../paper/controls/)
separates the effect of changing the timing query on identical inputs
from the effect of adding previously unscored inputs. Both changes of
sign survive a check of the internal logic.

## Reconstruct the decision

Direct uses the synthesis tool’s adder. Neural uses one carry graph
selected by a 2,410-parameter model. On the original matched layout at
the typical library corner, subtract Neural’s score from Direct’s.
Negative favors Direct. Each score is the largest eligible static
timing estimate for that lane on that input.
Weight the two 32-bit operands and starting carry uniformly.

| Paths available at each result bit | Inputs included | Mean gap in picoseconds | Lower score |
|---|---|---:|---|
| Latest path, either direction | Previously eligible 37.5% | −73.464 | Direct |
| Latest rising and falling paths separately | Same 37.5% | +69.096 | Neural |
| Same two directions | All inputs | −166.738 | Direct |

Grouping by starting carry and carry propagation length, the first
query covered 63 of 66 [classes](../asic/carrytile/bypass/records/directions/classes.csv).
The three it missed carried 62.5% of the probability and averaged
−308.238 ps. A path ending in the wrong direction can also hide a
shorter eligible path on an already scored input. The [peak scores](../asic/carrytile/bypass/direction-results.md)
did not move. The [plan](../asic/carrytile/bypass/directions.md) separated
the two effects in advance. The signs were findings.

The [internal check](../asic/carrytile/bypass/pin-support.md) used four
layouts and three library corners. With lane inversions off, all 3,072 path reports
passed the pin-direction and Boolean transmission checks throughout their
respective eligible input sets. Requiring every side input to be provably
constant excluded 36 reports, all on tagged layouts. In gate `_1609_`
on the exchanged tagged layout, a known zero masks the other input to
an AND operation. The masked input can lack a stability certificate
while the gate still transmits the desired transition. [Choosing again
after exclusions](../asic/carrytile/bypass/records/directions/logic/support.json)
changed some target bits but never reversed a winner on any input.
Settled logic leaves pulse shape, arrival order and register capture open.

## What prior work already establishes

| Question | Closest evidence and its limit here |
|---|---|
| Can AI optimize arithmetic or close timing? | [PrefixRL](https://arxiv.org/abs/2205.07000v1) searches adder graphs with synthesis feedback. [RTLScout](https://arxiv.org/abs/2606.06530v3) combines RTL edits and arithmetic choices. [TicTacBench](https://arxiv.org/abs/2609.23363v1) tests equivalence and post-route timing closure on 30 tasks. Their scores cannot rank this pair on a die. |
| Does a reported path carry a transition? | [Cheng and Chen](https://cecs.uci.edu/~papers/compendium94-03/papers/1994/dac94/pdffiles/23_4.pdf) distinguish stronger and weaker delay tests. [Wagner and Wunderlich](https://www.iti.uni-stuttgart.de/fileadmin/rami/files/publications/2017/ETS_WagneW2017.pdf) simulate variation across circuit instances. Here the exact fractions count operand triples on fixed models. |
| Has timing been compared with silicon? | [Wang, Bastani and Abadir](https://mtv.ece.ucsb.edu/licwang/PDF/2007-DAC.pdf#page=1) correlate path testing with timing predictions. [Saqib et al.](https://ece-research.unm.edu/jimp/pubs/TVLSI_2014_FINAL.pdf#page=1) measured within-die delay variation in a 90 nm floating-point unit. Three library corners on one placement supply no die sample. |
| Has arithmetic been instrumented openly? | [Venn](https://www.zerotoasiccourse.com/post/instrumenting-hardware-adders/) describes comparing adders. Tiny Tapeout’s [IHP 26b #136](https://www.tinytapeout.com/chips/ttihp26b/tt_um_echoworld424_tpv) describes configurable carry delay and a reference adder. [SKY 26e #672](https://www.tinytapeout.com/chips/ttsky26e/tt_um_deeksha5334_timing_margin) uses a padded adder as a failure detector. These project descriptions establish design precedents. |

This targeted comparison cannot establish scientific priority.
[OpenAI](https://openai.com/index/advancing-chip-design-with-our-models/)
also reports model-assisted logic changes through silicon bring-up.
The open question here concerns the cost of choosing between alternatives.

In the separate [522-layout comparison](../benchmark/trace/results.md),
fitted and uncorrected area–period selectors made identical choices on
all 12 reference tasks. They hit 11 minima yet averaged 0.809% excess
cost. Period alone hit nine and averaged 0.463%. Those scores retain
19 layouts that failed engineering checks. In the [placement study](../asic/carrytile/bypass/cross-results.md),
the two primary rules agreed on every held-out choice. Their losses
would tie for any outcomes. Neither study establishes AI superiority.

## A test that could overturn the interpretation

Freeze equivalent alternatives, exchanged lane copies and one common
draw of unseen operand transitions. Keep a representative draw separate
from cases chosen for disagreement. Score **one fixed choice per task**
against the best tested fixed alternative on that workload. Under the
[physical protocol](study.md), bracket the shortest reproducibly passing
period for each transition on each die. Propagate uncertainty into the
mean gap. Keep censored trials and conflicting replicas unresolved.

For the original matched layout, check whether the two-direction model
still favors Neural on the previously eligible subset and Direct on the
full draw. Publish both forecasts before measurement even if the signs
change. A resolved opposite order in either measured mean would refute
that forecast for this hardware and workload. Overlapping intervals cannot
settle it. **Fabrication and measurement remain on HOLD.**
