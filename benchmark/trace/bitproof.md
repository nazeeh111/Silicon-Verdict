# Check 261 carry circuits offline

Can a rule win more often and still cost more? In this modeled comparison, one choice on a 23-bit add/subtract circuit was expensive enough to do that. Check the programs, reconstruct the scores and try a different rule with Python 3.12 or newer. The default path uses only the standard library. Read the source before running it.

[Published forecast](https://github.com/nazeeh111/Silicon-Verdict/tree/430f1699b764e878e717960e24d2eb1eefe2d31c/benchmark/trace) · [Results and limitations](https://github.com/nazeeh111/Silicon-Verdict/blob/main/benchmark/trace/results.md) · [Public replication call](https://github.com/nazeeh111/Silicon-Verdict/issues/1)

## Run the checks

In the small archive, open `docs/carry/index.html` in a modern browser. All selectors, the numeric export and the Verilog downloads work locally. Links to the full project, other experiments and raw reports use the internet. In either the archive root or the full checkout, run

```sh
python3 -B benchmark/trace/crosscheck.py
python3 -B benchmark/trace/bitproof.py --export build/rtl
python3 -B benchmark/trace/test_bitproof.py -v
python3 -B benchmark/trace/faults.py
```

The export refuses an existing directory. Omit `--export build/rtl` for a read-only repeat. The generated modules all use the name `top`. Compile any one by itself. With Icarus Verilog on the path, also run

```sh
python3 -B benchmark/trace/faults.py --icarus
```

The proof covers 261 unique implementations within 24 tasks, **10,072 output bits** in all. A separate circuit fault in each implementation yields 261 counterexamples. The optional simulation checks **both** the original and changed output word for each of those inputs. The changed versions are temporary controls. The forecasts, routed layouts and published Verilog are unchanged.

| Relative to `benchmark/trace/` | Rows | Expected SHA-256 |
|---|---:|---|
| `layouts.csv` | 522 | `14a95807cbab8682caca6da684d00973836cc766b76ecebf4888c14f4e5c136c` |
| `decisions.csv` | 456 | `7b1ac57ab988ec3da8425f7891ad6c8c4273b5cf5435fc2665b7bb97d42a9bd1` |
| `witnesses.json` | 261 | `0c0050b5cfdaf6df8f4380e7b42510a50932dfba3f6ffab8fcfcd169f67c94c7` |

For example, open `build/rtl/add-17/brent.v`. Both operands 32,768 should sum to 65,536. The changed high carry loses bit 16 and gives zero. Check the first record in `witnesses.json`. Inputs and outputs wider than 53 bits require exact integers. A spreadsheet or a JavaScript Number can round them.

## How the verification works

`bitproof.py` takes the actual Verilog texts from `docs/carry/sources.js`. It treats the file as data, checks the roster and SHA-256 of each module against the pinned prediction file, then interprets a closed set of statements. Every register-free source uses explicit equal-width buses. The reader accepts direct arithmetic, complement and control forms, shift-add expressions, the generate/propagate networks and the final sum. Unrecognized text, missing drivers and forward references stop the check. It does not evaluate source as Python or run a synthesis command.

The implementation and specification each produce a reduced ordered binary decision diagram for each output bit, following [Bryant's representation](https://people.eecs.berkeley.edu/~russell/classes/cs289/f04/readings/Bryant%3A1986.pdf). The order starts with the optional control and continues with `a[0], b[0], a[1], b[1], …`. A node with equal low and high children collapses to that child. All other nodes share one table keyed by the variable and two child identities. Both sides must reach exactly the same root for every output. The implementation evaluates each accepted gate. For a word expression it uses a ripple adder with width truncation.

The specification uses integer columns. For `a + m*b + r` it starts with coefficient `m` equal to 1, −1, 3 or 5. In controlled subtraction the control selects −1. Only carry-in addition starts with the external bit as `r`. At column `i` form `u = r + a[i] + m*b[i]`, emit `u mod 2` and carry `floor(u/2)` to the next column. The equality `u = 2*floor(u/2) + (u mod 2)` also holds for negative values. Induction over columns yields the requested low bits. The final carry is discarded. Controls enumerate all 2,048 four-bit input tuples across the six functions, including both settings of the two control-bearing operations.

An early checker advanced the carry before reading the bit. Zero plus one exposed that bug. The exhaustive test includes this case. For networks, `faults.py` drives the top carry from column zero. For direct arithmetic, it substitutes a different word operation. It walks the XOR of the first differing roots to a satisfying assignment and independently evaluates the requested whole-word arithmetic using Python integers. Icarus checks those exact assignments against the two Verilog modules.

## Independent scoring exercise

Before reading `decisions.csv`, take the reference tasks from `predictions.json`. For each program in `layouts.csv` compute the product of area and the largest of the three corner periods **within each orientation**. Use the larger product of the two orientations. For each rule, divide the selected cost by the minimum within the task and subtract one. Count ties for the minimum as wins and average the fractions with one vote per task. Keep the qualification flags. Report the result with all 12 reference tasks and with only the 10 whose every layout passed. Never silently replace a flagged layout with a later repair.

A useful independent report includes your version, the input digests, the first differing case, the interval or decision rule you tested and whether you used a separately written implementation. Do not post private identifiers.

These are two-state combinational checks and isolated simulated ASIC estimates. They say nothing about unknown logic levels, glitches, registered timing, integrated signoff, laboratory access or fabricated devices. The fabrication decision remains **HOLD**. No part of this archive authorizes hardware operation or submission. The full repository preserves the model, upstream attribution, original SAT checks, raw workflow references and later engineering repairs.
