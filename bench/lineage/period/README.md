# One pattern, two copies, three timing corners

**Zero of the eight comparisons have a common period at ±25 ps in both timing calculations.** The most favorable OpenSTA result occurs on addition and fails the SDF screen. The same input and output bit must serve both implementations and both copies. The period may vary by timing corner. This development test uses the unmodified [Johnson practice layouts](../monitor/) and a held command. No chip was measured.

## Census and matched choices

We [specified](plan.md) the order, random seeds, control rule and perturbation radii before choosing inputs. Out of 17,981,440 changing triples, a forward search and a separate backward netlist traversal agreed on 11,145,688 eligible triples in 20,428 path classes. Each triple is an old 16-bit word, one flipped bit and one observed output bit in one contrast. The direction matters. The triple must have four unambiguous paths with known stable side inputs.

| Task | Textbook eligible | Graph eligible | Pass ignoring controls, textbook | Pass ignoring controls, graph |
|---|---:|---:|---:|---:|
| Add | 1,467,392 | 1,576,960 | 0 | 0 |
| 3A + 5B | 1,418,728 | 1,377,696 | 138,592 | 163,366 |
| Sub | 1,423,872 | 1,333,760 | 261,760 | 150,528 |
| 5A + 7B | 1,254,584 | 1,292,696 | 92,192 | 38,620 |

The last two columns sum to **845,058**. Requiring the smallest arithmetic period to exceed the static control ceiling by more than 50 ps eliminates every one. The same outcome holds with the matched-copy relaxation at this radius. The population is a count of logical inputs. It supplies no estimate of die yield.

We [locked 32 choices](https://github.com/nazeeh111/Silicon-Verdict/commit/2e9899243b982aa775d74ed03846f2cdaba8d254) and charged each policy eight comparisons. There were 25 distinct contrast, word, flip, bit and order combinations. The full gate test checked 1,200 byte values on 25 distinct transitions across the two layouts and caught the polarity fault in each. All 384 timing assignments mapped to 300 distinct [OpenSTA reports](https://github.com/nazeeh111/Silicon-Verdict/tree/71ab7633630736983fcda548ada88be871adc9bb) with the exact ordered pin and transition sequence. SDF intervals and case-constrained STA share source inputs. Agreement is a sensitivity check within digital timing.

| Chosen policy | SDF pass /8 | STA pass /8 | Common to both /8 |
|---|---:|---:|---:|
| Maximize common margin | 0 | 1 | 0 |
| Maximize matched margin | 0 | 1 | 0 |
| Ignore controls in selection | 0 | 0 | 0 |
| Uniform draw | 0 | 0 | 0 |

The two STA successes are the **same addition trial** with textbook faster. STA gives control gap 62.523 ps and separation 93.069 ps. The original SDF score is −368 ps. No reversed order passes the STA test. Keeping controls matters. A [separate follow-up](../pulses/plan.md) tests the controls that switch in the two-edge command. Each prediction retains the original 250 ps timing allowance. Failing that allowance does not predict an incorrect output bit.

## Reproduce

```sh
python3 -m bench.lineage.period.check
python3 -m unittest bench.lineage.period.test_model bench.lineage.period.test_check -v
python3 -m bench.lineage.period.check --fetch
```

The offline checker reranks the classes, verifies the draw by cumulative rank, reads the signed reports and recomputes [every decision](result.json). The third command retrieves the public source trees and verifies every mask, including the selected paths and forced pins, against the routed gate netlists. Use `--raw` with those Git objects present. For fresh SDF generation of the predictions and fresh STA use the [pinned job](../../../.github/workflows/period.yml) and compare with [the recorded run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49268012416).
