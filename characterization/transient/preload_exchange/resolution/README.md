# Which crossing comes first?

[Plan fixed before the tighter simulations](https://github.com/nazeeh111/Silicon-Verdict/blob/65da76aeb74d638c39eed14c3089d61e17dab1f1/characterization/transient/preload_exchange/resolution/plan.md) · [36 rows of endpoint data](intervals.csv) · [Decision record](results.json) · [Original and recovered archives](../records/followup)

At the original 2 ps setting the modular input gave a −1.050 ps gap by interpolation. Both crossings fell between the same two samples, so their order was uncertain. At the finer 0.5 ps setting **Direct crossed first at nominal load**. The difference lies between −1.5 and −0.5 ps by sample times. With a 20% reduction in the two approximated loads the order changed. Choosing Neural bit 30 instead of bit 31 kept Neural first for every load and both operands.

## One selected slow-corner case

We selected a falling carry with 31 low propagate bits in the exchanged placement after examining the first simulations. All four columns subtract the last Neural half-supply crossing from Direct bit 29 (physical index 61). Positive means Neural arrived earlier. The first two use Neural 31, selected using the typical library. The last two use Neural 30, selected for the slow view. Both choices are evaluated on the same waveforms. Each entry gives the 0.5 ps interpolation and the interval from the adjacent samples, in ps.

| Scale | Fixed, original | Fixed, modular | Slow, original | Slow, modular |
| --- | ---: | ---: | ---: | ---: |
| 0.8 | +28.006 [27.5, 28.5] | +29.591 [29.5, 30.5] | +68.641 [68, 69] | +69.613 [69.5, 70.5] |
| 1.0 | −2.682 [−3.5, −2.5] | −1.091 [−1.5, −0.5] | +36.232 [35.5, 36.5] | +37.206 [37, 38] |
| 1.2 | −34.341 [−35, −34] | −32.743 [−33.5, −32.5] | +2.792 [2.5, 3.5] | +3.769 [3, 4] |

The modular input changed the fixed gap by +1.585 to +1.598 ps. The much larger movement across rows came from changing the approximation at the model boundary. The scale applies only to 699 omitted receiver loads and 3,167 grounded couplings to excluded nets. Their nominal totals are 1.85491996 and 1.02034426296 pF. Wires, couplings within the model, extracted ground capacitance and device models stay fixed. This test supplies neither a probability distribution for the errors nor estimates of manufacturing variation.

The 1 and 0.5 ps runs also change solver tolerances. Across the 12 contrasts their interpolations differed by 7 to 10 fs. In all 12 the half-step bracket excludes zero, both grids agree in sign, both endpoints have a single crossing and the absolute half-step gap exceeds twice the change plus 5 fs. These are the [registered tests](decision.py). Precision of the printed difference is not a claim of experimental accuracy. This is a reduced circuit simulation. Setup, a capture decision and chip speed require separate evidence.

## Interruption accounting

Three initial jobs produced eight complete traces and four output allocation failures. Only those four missing 0.5 ps decks were rerun, in series within each load. The [original manifests](interruptions.json) and [failure checks](restart.py) prevent replacement of successful traces. In all 12 traces dynamic gmin stepping failed at startup and true gmin stepping completed. Two readers checked 450,168 rows across both grids and both operand settings. An initialization fallback is recorded separately from an interrupted trace.

| Load | Initial job | Kept | Serial job | Recovered traces |
| --- | --- | ---: | --- | ---: |
| light | [51598202519](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51598202519) | 2 | [51612561804](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51612561804) | [2](https://github.com/nazeeh111/Silicon-Verdict/tree/0448ce643a2bdc23fc920095c7f0d0d74c9a9f4c/audit/transient/reports) |
| nominal | [51598180568](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51598180568) | 3 | [51612579425](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51612579425) | [1](https://github.com/nazeeh111/Silicon-Verdict/tree/003a28f5c63b15b0516e633c0cb2291be91d5e94/audit/transient/reports) |
| heavy | [51598229252](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51598229252) | 3 | [51613042462](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51613042462) | [1](https://github.com/nazeeh111/Silicon-Verdict/tree/f22f8d371252d170488666f76b12094ed21bfa5d/audit/transient/reports) |

## Reproduce

From the project root, the first command checks the retained measurements, arithmetic and registration. The tests rebuild differences and signs directly from the CSV. The final command also fetches the public raw archives if missing, reconstructs each deck, checks the capacitor changes and reads the original waveforms and solver logs.

```sh
python3 -B -m characterization.transient.preload_exchange.resolution.score
python3 -B -m unittest characterization.transient.preload_exchange.resolution.test_score
python3 -B -m characterization.transient.preload_exchange.resolution.score --raw --fetch
```

To rerun the simulations, use the repository's manual **Independent clean build** stages `transient-operand-resolve-light`, `transient-operand-resolve-nominal` and `transient-operand-resolve-heavy`. The `resume` stages bind to these particular historical failures. They are unsuitable for a new partial run. Use new evidence references for a new computation. No fabrication clearance follows from this analysis.
