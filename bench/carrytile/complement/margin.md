# How much byte contrast is possible at the same test cost?

For two registers to be jointly observable, each selected bit must differ from its preload in the same trial. A branch may have its own witness. An independent question is how much of the surrounding byte changes. This matters when screening operand choices for a future instrument. A larger Hamming distance alone cannot establish a timing, energy or detection advantage on hardware.

The [earlier study](simultaneous.md) found the minimum number of complementary pairs with every byte changing at least three bits. The following retrospective optimization keeps those requirements and maximizes a second score. A **strong byte** is a row and byte index whose minimum distance is at least four over all representatives, their complements, both final carries, addition and bypass. The complementary bypass words force a ceiling of four. A strong row has four strong bytes. Each of the 99 mandatory row labels contributes four bytes to the score. Test cost counts all 16 transactions per pair.

| Coverage requirement | Pairs | Transactions | Earlier strong bytes | New strong bytes | New strong rows | Eligible comparisons with both witnesses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fit to six layouts | 190 | 3,040 | 200 | 347 | 50 | 4,440 / 4,536 |
| Fit to eight layouts | 190 | 3,040 | 196 | 346 | 49 | 4,536 / 4,536 |
| All positions | 374 | 5,984 | 156 | 330 | 33 | 4,536 / 4,536 |

All three maxima are attained at the earlier minimum cost. The first fit still misses 96 comparisons on the two additional layouts. No schedule earns credit for the 216 comparisons without a target in both lanes. The all-position construction passes the same 143,616 branch, direction and position checks. Endpoint lists and all original schedules were public before this analysis. The [previous simulation receipts](simultaneous-gates.md) apply to their original operands only.

## Cost of the last strong bytes

| Fit | Pair budgets at which the optimum increases | Maximum strong bytes at those budgets |
| --- | --- | --- |
| Six | 190, 191, 192, 193, 194, 196 | 347, 348, 349, 350, 351, 352 |
| Eight | 190, 191, 192, 193, 194, 195, 197 | 346, 347, 348, 349, 350, 351, 352 |
| All positions | 374, 375, 376 | 330, 331, 332 |

A budget is an upper limit. In the eight-layout fit, 196 pairs buy the same maximum as 195. Strengthening row 11 costs two more pairs because its original allocation was just one. The two all-position improvements cost one pair each on rows 3 and 36. Larger budgets cannot raise any of the three final scores.

## A small upper-bound certificate

The [general slice result](balanced.md) explains the first obstruction at any positive width. An even-width slice with a single zero in its propagate mask loses exactly one bit of worst-case distance. The remaining steps enforce the paired requirements.

1. Let the first zero of the propagate word be at bit `k`. In its byte, write `r = k mod 8`. The complete lower bytes propagate the initial carry unchanged. Swap the two members of each pair if necessary so that stored bit `r` is zero. This preserves all byte tests and the set of trials. For a strong stop byte the preload must contain four ones. Enumerate all 256 byte values and test both sums by integer addition. Forty-four rows have no candidate. When all 32 bits propagate there is no stop.
2. For all-position coverage, twenty more rows have candidates but no simultaneous bypass witness for some two positions. For example, the 12 candidates for row 4 all set bit 5 while clearing bit 4. Their complements leave these bits opposite. No constant bypass word can change them together. Thus at least 64 of 396 bytes must remain below four even with unlimited pairs.
3. For each remaining row, retain only the witness requirements whose two positions lie within the stop byte. Discard the other three bytes and any cross-byte requirements. This relaxation makes the problem easier. Enumerate multisets of candidate octets, allowing repetitions, below the proposed improved cost. One- and two-pair failures suffice for the fitted cases. The all-position case also tests three pairs. The relaxation excludes every cheaper strengthening recorded in the [upgrade list](records/margin.json).
4. A row below the all-strong threshold can contribute at most three strong bytes. Independent row costs add because the primary protocol counts repeated labels separately. Each upgrade adds at most one strong row and therefore one byte above this bound. Taking the cheapest required increments first gives the upper bound at every budget.
5. Finally check explicit 32-bit operands in the [independent verifier](verify_margin.py). Each menu attains that bound, including every cross-byte requirement dropped above. It follows that the row and byte objectives are simultaneously optimal under these constraints.

## Construct and check

The [builder](margin.py) keeps the two possible incoming carries for each byte and the stored values at relevant positions. For the fitted lists it imposes the stronger floor away from the stop, merges states with equal possible continuations and covers the remaining obligations. For the all-position schedules, small tables supply legal stop bytes, balanced lower bytes and high bytes valid for either incoming carry. The checker uses separate byte enumeration and full integer sums. Its lower bounds do not depend on the particular tables or the word search.

~~~sh
python3 -B -m bench.carrytile.complement.margin
python3 -B -m bench.carrytile.complement.verify_margin
python3 -B -m unittest -v bench.carrytile.complement.test_margin
python3 -B -m bench.carrytile.complement.margin --menu eight --pairs 197
python3 -B -m bench.carrytile.complement.margin --menu universal --pairs 376
~~~

The last two commands print representative stored words in zero-based row order. Set `A = P XOR Q` for each word, then include both full complements and all controls. Do not relabel the old simulated readouts with these words. A future test must freeze the exact schedule with its own timing predictions, use separate runs and keep all intended repetitions.

## Prediction for the follow-up logic check

The schedule file has SHA-256 `dbf85ebf212e31bcc7d8c170c1e674127c268c75be3765eb248bbbaeb7ff8873`. Before executing the new words on gates, predict exact equality for each complete stopped scan and every eligible two-register retention and restoration. Use all eight bare layouts. Count each reset-isolated command once for computation, but report the numbers of distinct and scheduled transactions separately. Test all three primary menus and all of the alternative rows in the cost table. Check each alternative alongside its original row, including both complements, four branch and launch settings and both carry directions.

A failed byte, inaccessible register, mismatched model or missing layout invalidates a complete replay. Do not discard the failing input or change the old reports. This is a functional prediction on previously studied netlists. It makes no claim that path delays, transfer rankings or measured costs will remain unchanged. A physical campaign needs a separate, pretest freeze.

The [subsequent gate check](margin-gates.md) reports all eight layouts and separates explicit 64-bit retention from the symbolic result for any subset.
