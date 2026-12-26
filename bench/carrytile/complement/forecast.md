# Preload and readout predictions

The [protocol](plan.md) was public before the operand search. These predictions precede the new gate readouts. The [frozen record](frozen.json) identifies the 99 pairs, all 1,584 command streams per layout, the single-bit masks, the two stopped readbacks per trial, the expected forced and restored bytes and the four-edge control transactions. Its SHA-256 is `2de548a6c972ba054af8a57df9f2c090e79bd8ea31e553139e92b5abc2bab158`. All results on this page are arithmetic or formal, with no measurements.

## What the second preload buys

An earlier rule selected a single input for each launch direction. We now allow two related preloads for both directions. There are 720 distinct input and bit settings selected by the original path reports. Count an arithmetic observation as exposed only if its own stored bit disagrees with its correct answer. Apply the same test to the bypass at those positions. A paired credit requires exposure in at least one of the two runs, with a fault that persists under both stimuli. We have no evidence that a physical fault would behave that way.

| Original or chosen first input | Arithmetic, first alone | Bypass, first alone | Arithmetic, both | Bypass, both | Worst byte distance ≥ 3, settings out of 198 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 378 | 350 | 720 | 720 | 16 |
| Earlier byte rule | 359 | 369 | 720 | 720 | 138 |
| Earlier protected modular | 620 | 114 | 720 | 720 | 139 |
| New matched pair | 366 | 340 | 720 | 720 | 198 |

The complement identity gives every row full paired coverage. The [new search](design.py) improves the minimum separation in the result bytes under a **different constraint**. It allows high output bits above the carry stop to change. It doubles the stimulus count compared with a single setting. A particular capture can remain wholly blind to its target bits. For instance, test 253 exposes all three nominated bit positions on its first input and none on its complement.

The earlier protected modular rule exposes 620 arithmetic positions on its first input. The second input adds 100 positions across 89 settings. On the new schedule 192 of 198 active settings need both preloads to cover all their nominated positions in both branches. The full study keeps the same two-preload schedule throughout, including the six other settings.

## Why the count is exact

Fix P, the bitwise XOR of the inputs. Choosing a Q byte fixes the corresponding A byte and the next two carry bits for sums with incoming carry zero and one. For a fixed byte-distance threshold, all prefixes ending with the same pair of carry bits admit the same continuations. Their counts add. The lexicographically least prefix cost for each pair is sufficient because each later byte adds the same cost to either prefix for a fixed continuation. The three costs count changes to the original sum, changes to Q, and the integer value of Q. Carry out is discarded. The independent [bitwise verifier](check.py) tracks distances one bit at a time, then classifies complete prefixes by attained distance. Both also agree with full enumeration on smaller words.

Of 99 rows, 55 have maximum worst-byte distance four and 44 reach three. Four is an upper bound because distances to the two bypass bytes sum to eight. Complementing Q exchanges its two bypass distances and exchanges its two arithmetic distances. The pair therefore has the same minimum as its first word. The two matched overrides also attain the optimum.

Yosys proved the transition and exposure identities for arbitrary 32-bit inputs and either carry. Both false extensions produced counterexamples. The Boolean proof concerns a fault that retains a stored bit. Timing, analog behavior and the probability of any particular fault remain unknown.

## Verify or regenerate

~~~sh
yosys -Q -s bench/carrytile/complement/contract.ys
python3 -IB bench/carrytile/complement/check.py
python3 -Bu -m bench.carrytile.complement.design
python3 -Bu -m bench.carrytile.complement.vectors --example 253
python3 -Bu -m unittest discover -s bench/carrytile/complement -t . -v
~~~

Use `--export build/complement-inputs` on the fourth command for the exact files in a fresh directory. The two hexadecimal examples show the pulse commands. The exported step stream also contains all stopped address changes. None of these commands touches equipment. Keep a separate independent clock record for any future lab work.
