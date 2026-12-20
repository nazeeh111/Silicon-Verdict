# Identical operands on the six routed circuits

**At the typical corner no one common input can witness all four Direct and Neural maxima. The ranking reversal persists on the closest common input.** This is a follow-up analysis of the selected timing paths. It uses the same placements and library files as the original comparison. The [question](common-input.md) was committed after observing the aggregate ranks and the 48 strict exclusions and before comparing their input intersections.

| Corner | Direct minus Neural in the first layout | In the exchange | Smallest worst shortfall |
|---|---:|---:|---:|
| Fast | −446.051 ps | +128.096 ps | 0 ps |
| Typical | −571.063 ps | +247.511 ps | 101.764 ps |
| Slow | −1,066.468 ps | +375.976 ps | 0 ps |

The input for these rows is a falling carry and complementary operands. At typical, Direct's selected path to bit 31 starts at zero. Neural's selected path to bit 31 starts at one. One shared operand pair cannot make the same arithmetic result bit start with both values. The slowest eligible selected path for Neural is then at bit 30, falling short of its score by 101.764 ps in the first layout and 41.382 ps in the second. The choice follows the prespecified minimum of the largest of the four shortfalls. A different common input, with 31 low propagate bits and a stop at bit 31, instead favors Direct in both layouts by 818.985 and 67.629 ps. A different unreported path to an endpoint could dominate either observation.

## Exact input accounting

For a fixed carry, partition the 64 input bits by the count k of low consecutive ones in A XOR Q. The transition propagates through those k bits and the next bit if one exists. At a changed result bit below k the initial value is one minus the incoming carry. At the first zero the initial value is the carry. Higher bits cannot change with the incoming carry. Each class therefore fixes the transition directions. For k below 32, there are 2^(63−k) ordered operand pairs. At 32 there are 2^32. The 66 classes for both polarities contain exactly 2^65 launches.

For each of nine layout-pair and corner comparisons we selected the greatest eligible reported period for each lane within a class. A stable-side result for that whole class requires the exact number of strict witnesses to equal the full class support, or zero for exclusion. Partial support would make this shortcut indeterminate. There was no partial case. An incomplete class lacks a selected path in at least one lane. A resolved reversal requires both differences to exceed 50 ps in magnitude with opposite signs.

| Eligibility test | Complete rows of 594 | Resolved reversals | Layouts with both maxima of 18 | Pairs with all four maxima of 9 |
|---|---:|---:|---:|---:|
| Strict side inputs | 563 | 163 | 13 | 5 |
| Boolean cofactors | 570 | 166 | 13 | 5 |

These rows weight distinct classes equally to stress different carry lengths. They are not a population rate. For instance, under independent uniform 32-bit operands and balanced launch signs, a falling carry with all 32 propagate positions represents just one in 2^33 launches. The [compressed results](records/common-input.json.gz) give integer counts as well as exact word-space weights for every outcome. Use an integer-preserving reader for counts above 2^53. All 36 individual maxima had strict witnesses under the frozen minimum-cost assignment. No winning program changed when restricting to those hits.

Run `python3 -IB asic/carrytile/check_common.py` from the project root to repeat the independent addition-based calculation. Run `python3 -B -m asic.carrytile.common_input` to rebuild the full dataset, and `python3 -B -m unittest asic.carrytile.test_common` for exhaustive small-width and corruption checks. The original maxima and the matched-input summaries answer different questions. This calculation does not determine the true longest activated path, analog failure boundary or policy performance in silicon.
