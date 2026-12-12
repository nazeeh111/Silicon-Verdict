# Can an input-specific reference change the decision?

**Every comparison still fails.** A timing analyst could reasonably ask whether a static worst-case reference is too conservative when the data path is conditioned on actual input values. We gave the three reference paths the same constraints as the data path. The closest margin improves from −96.340 to −72.840 ps. It still misses even a zero-error test.

[Plan](plan.md) · [Original study](../crossmap/README.md) · [Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49015922425) · [Reports](references.json) · [Scores](scores.csv) · [Immutable evidence](https://github.com/nazeeh111/Silicon-Verdict/tree/c1ef5b133496a84cd75008063471399f88c65f45/audit)

## Holding data timing fixed

The two routed netlists implement a single rising transition at UI0 with the command held at 255. That transition changes only bit zero of the echo and the two XOR reference outputs. The individual lane logic has six distinct directed reference queries per layout before varying the library. All 36 reports matched the expected pins and edges. The joint reference assignment depends on the low bit of each input byte. Independent gate evaluation verifies the four masks, each covering 16,384 starting words. The reference masks did not split any of the 442 original data classes. All 455,584 eligible triples retain their original paired timing margins.

The table reports required lead in ps. Each range spans four input classes. Within a class the reference is always the **largest** required lead across the echo and both XOR copies.

| Mapping | Corner | Original reference | Conditional maximum range |
|---|---|---:|---:|
| AREA 0 | Fast | 841.788 | 814.057–831.719 |
| AREA 0 | Typical | 1,208.465 | 1,175.035–1,188.655 |
| AREA 0 | Slow | 1,826.570 | 1,760.191–1,789.541 |
| DELAY 4 | Fast | 2,087.018 | 2,066.904–2,079.683 |
| DELAY 4 | Typical | 3,056.221 | 3,030.304–3,039.283 |
| DELAY 4 | Slow | 4,748.224 | 4,697.656–4,709.919 |

No reference reduction exceeds **66.379 ps**. Among all trials retaining pairwise separation above 50 ps in each layout and corner, even the smallest necessary uniform reduction in the earlier static ceiling was 728.654 ps on the 1 fs grid. This alone precludes a qualifying choice after the correction. The exhaustive calculation also reports what happens under the zero-error rule.

| Direct against | Best A, B, bit | Original (ps) | Conditional (ps) | SDF variant (ps) | Further uniform reduction for a 50 ps pass (ps) |
|---|---|---:|---:|---:|---:|
| Add / Skew | 1, 1, 0 | −96.340 | −72.840 | −469 | 690.349 |
| Add / Select | 50, 13, 6 | −238.433 | −238.433 | −688 | 964.283 |
| FIR / Select | 2, 8, 3 | −1,473.124 | −1,434.819 | −1,670 | 1,574.010 |
| FIR / Split | 26, 0, 4 | −1,336.215 | −1,297.910 | −1,579 | 1,566.293 |

Inputs in the table maximize the conditional score. The SDF choice and last column each optimize separately. In the last column data leads are fixed. Replacing or moving reference logic may also alter those leads. The SDF diagnostic subtracts the highest reference upper endpoint from the data's lower endpoint at each corner. In all 36 reference reports the retimed conditional requirement **exceeded** the corresponding upper endpoint of the SDF sum, by 13.619–232.608 ps. The SDF intervals describe alternatives in a timing file. Using them as error bounds for another analysis or a device would be unsound.

## Reproduction

```sh
python3 -m characterization.controlcase.audit
python3 -m unittest characterization.controlcase.test_controlcase -v
python3 -m characterization.controlcase.audit --fetch
```

The compact replay parses the 36 new reports from main, rechecks the original scores and recomputes all optima. The third command recovers the pinned Git evidence, evaluates both netlists, recomputes all class masks and margins and regenerates the gate tests. Use `--raw` in an offline bundle clone. With the IHP library installed and Icarus Verilog on PATH add `--gates`. Both edge orders passed 608 read checks and 3,744 pin checks across the two netlists. Inverting one echo D pin expectation on each layout caused both tests to fail. The [workflow](../../.github/workflows/controlcase.yml) restores the libraries and reruns OpenSTA from the pinned source.

This study follows a failed [transfer test](../toggle/README.md) and uses only those two disclosed layouts. Changing the reference model never changes the original score of 0/4. No hardware, operator calibration, future forecast or signoff is inferred.
