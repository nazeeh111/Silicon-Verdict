# Making an omitted capture visible

Both headline examples in the [one-tile study](../../../asic/carrytile/common-results.md) have the same weakness. The correct answer is the word already in storage. We changed which operand bits are stored while preserving every bitwise generate and propagate signal. The result is a pair of tests with the same predicted reversal and at least three changed bits in every returned result byte.

This [plan](plan.md) was [published](https://github.com/nazeeh111/Silicon-Verdict/commit/8b7f3949e9c100c98ee0ffe7962c3014c193e83a) after inspecting the old failures and working out the two headline examples by hand. The [program and predictions](https://github.com/nazeeh111/Silicon-Verdict/commit/a620807caf848cc758252c8cda497278236fa677) preceded the new routed run. The evidence consists of an exact finite optimization and functional simulation on existing routed logic. No physical speed, power, error probability or manufacturing improvement follows.

## Reproduce the selection

Only [verify.py](verify.py), [results.json](results.json) and Python 3.12 or later are needed for the first command. The second and third commands check all 99 pairs and the complete six-layout archive in a checkout.

~~~sh
python3 -IB bench/carrytile/preload/verify.py
python3 -B -m unittest -v bench.carrytile.preload.test_design bench.carrytile.preload.test_recordings
python3 -B -m bench.carrytile.preload.archive
~~~

Recover the original public [Linux evidence](https://github.com/nazeeh111/Silicon-Verdict/tree/bdd1a24d959f8a779ea2b372dfd986669704bd72/audit/carryline-reports) with `python3 -B -m bench.carrytile.preload.archive --fetch`. To rerun the [gate simulations](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50704717358), use the repository toolchain and an unused output directory.

~~~sh
python3 -B -m bench.carrytile.preload.drive --fetch --out build/operand-replay
python3 -B -m bench.carrytile.preload.compare build/operand-replay
~~~

## Two comparable tests

The two new pairs keep A constant. As before, only the high bit of Q changes. Q is the word that a missing clock leaves behind. The distance is the minimum over all four bytes and all four possible final words, including the held and bypass controls. Both displayed arithmetic results use a falling carry.

| Low ones | A | Preload Q | Completed sum | Minimum distance | Direct minus Neural, primary | Exchange |
|---:|---|---|---|---:|---:|---:|
| 31 | 0F0F0F0F | 70F0F0F0 | 7FFFFFFF | 3 | −818.985 ps | −67.629 ps |
| 32 | 0F0F0F0F | F0F0F0F0 | FFFFFFFF | 4 | −571.063 ps | +247.511 ps |

Negative differences favor Direct. We recomputed the differences from the same selected static paths after checking the transitions with the new stimuli. The two tests agree on the primary choice and disagree on whether to transfer it. A missed capture now disagrees with a correct byte even if up to two bits of the retained byte are also misread. This observation assumes a verified preload and a known expected word. **Continue to require the status, extra count and an independent clock trace.** An [extra read pulse](../README.md) after capture can leave all 142 stored bits unchanged.

## What the optimizer can change

Exchange A and Q at any subset of the positions where they differ. Every column keeps its unordered input pair. Both `A XOR Q` and `A AND Q` stay fixed, so carry propagation, generation and the integer sum stay fixed. With a verified starting word, the possible correct outputs are the low 32 bits of `A + Q` and `A + Q + 1`, zero and all ones. The last two come from bypass. In each byte compare the candidate stored value with each of the four output bytes.

The allowed swaps in different bytes are independent. Maximizing each byte's smallest Hamming distance therefore attains the maximum of the smallest distance across the entire word. At most 256 assignments per byte suffice. Distance four is an upper bound because distances to the two bypass words sum to eight. In the first example the high byte of Q has its top bit fixed to zero, and the outputs include 00 and 7F. Distances to those two sum to seven, so three is the best possible minimum. Both examples attain their bounds. The common A is the smallest of 12,005,000 choices that attain every local maximum on both examples.

For each possible threshold, multiply the four counts of byte assignments that meet it. Subtract consecutive products to get the number of whole-word assignments at each exact score. The [independent verifier](verify.py) instead generates possible Q bytes, combines their distributions by the minimum operation and checks the chosen tie rules. It verifies 94,489,149,439 assignments by counting. For the 13 inputs with at most twelve interchangeable bits, it also enumerates all 8,191 assignments directly. Each input contributes its own probability distribution in the [results](results.json). Large interchangeable sets receive no extra weight in the mean.

## Comparison with fixed choices

Each of the 99 pairs has two initial carries and four control settings. The first two count columns use 792 settings. The last three use 99 pairs. An unchanged word means that an omitted capture and a correct capture leave identical result words. The same settings recur in each layout.

| Preload rule | Unchanged word | At least one unchanged byte | Score zero | Score ≥3 | Score four |
|---|---:|---:|---:|---:|---:|
| Original | 70 | 214 | 33 | 8 | 0 |
| Exchange every bit | 70 | 182 | 33 | 25 | 0 |
| Exchange alternating bits | 6 | 150 | 26 | 7 | 1 |
| Optimize each pair | 6 | 150 | 26 | 69 | 21 |
| Optimize with common A on both examples | 6 | 150 | 26 | 69 | 21 |

The coupled rule strictly raises the worst-byte score on 71 pairs relative to the original, 65 relative to full exchange and 66 relative to the alternating mask. It reduces the score on none. The alternating mask already reaches the same number of unchanged words and bytes. The benefit over that baseline is a larger minimum distance on 66 pairs. The experiment offers no estimate of how often such errors occur.

**Why six remain.** This lower bound is a post-search observation. For A = Q = 0 the sole legal preload coincides with both the zero-carry sum and a zero bypass. Each occurs twice. With A = 0 and Q = 1 the only legal preloads are zero and one. The former matches zero bypass and the latter matches the zero-carry sum. Each choice contributes at least two more matches. These six are unavoidable under the stated intervention. More generally a pair forces at least one match only if every legal Q is among the four completed words, so the verifier can check the lower bound without a large search.

## What changed inside the gates

We read all 27 addresses forward and backward both before and after a two-edge burst. Across the six layouts all 513,216 returned bytes matched the reconstructed banks. The separate four-edge observer collected another 90,288 bytes and watched the same internal ports used in the [earlier experiment](../../../asic/carrytile/direct-observations.md). Among 7,531,920 settled pin values, 63,976 changed at 186 distinct layout-specific pins. Every held control agreed with the corresponding active observation ending at the same carry.

Across 228,096 paired checks the number matching the signed path stayed at 95,667. The 93,489 with strict support all passed again. No selected direction or side-input stability classification changed. [The record](records/findings.json) keeps both the pin differences and the unchanged classifications. Timing reports repeat across the three corner-specific path lists. The simulation has no annotated delays. A pulse arriving late, a glitch, different internal switching or supply droop can still change a real threshold.

## Scope of the result

Robust adder path testing has a much broader fault model. [Becker and colleagues](https://cecs.uci.edu/~papers/compendium94-03/papers/1996/edt96/pdffiles/09b_3.pdf) study complete suites under that model. [Bareisa and colleagues](https://doi.org/10.1049/iet-cdt.2013.0096) address functional test generation with state across clock cycles. Our objective is distinguishability of one specific acquisition failure while keeping the adder's propagate and generate bits fixed. No claim of priority or of general delay-fault coverage is made.
