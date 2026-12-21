# When to stop testing the controller

These are fitted, zero-delay digital experiments with two **known** configurations. Each challenge resets, broadcasts Q, arms and captures on one edge with A, then reads eight arithmetic results. One symbol is the full vector of eight bytes. The unknown condition must stay fixed throughout the run. None of these schedules tests a physical board or estimates defect incidence.

[Original experiment](plan.md) · [Error model](reserve-plan.md) · [Distance prediction](distance-plan.md) · [Order prediction](prefix-plan.md) · [Proof data](minimum.json) · [Decoder trials](decoding.json)

## Fixed transfer test

The old probe and test list were fitted to one inversion at a time. [Their first use on pairs](transfer/outcomes.json) preceded the present optimization. For each image the new population contains a healthy response, 41 single interventions and all 820 unordered pairs of those 41 shared sites. There is also one isolated control outside this family. Two labels belong to one class exactly when they have identical eight-byte vectors at every one of the 65,536 inputs. The two echoes are reserved for a [separate question](wire.md).

| Outcome | Original image | Exchanged image |
|---|---:|---:|
| Pairs indistinguishable from healthy | 12 | 18 |
| Pairs indistinguishable from a single inversion but different from healthy | 104 | 140 |
| Pairs outside both groups | 704 | 662 |
| Distinct classes including singles and healthy | 486 | 426 |
| Detectable **pairs** missed by A = 6, Q = 0 | 23 | 15 |
| Distinguishable **class pairs** still tied after A = 19, 30, 47 with Q = 0 | 36 | 34 |

Use the healthy class as a label for an observed function. A member of that class may have two interventions. No arithmetic probe in this model can distinguish such a pair from the healthy response. The raw population above has multiplicities. The design objectives below count each class once.

## Exact fits and matched budgets

The address is A + 256 Q. A common list must work in both images. A detection obligation compares each nonhealthy class with the healthy one in its own image. Identification compares every two distinct classes in that image. Hence 910 and 208,380 obligations respectively. A chosen input covers an obligation if the symbol differs. No comparison crosses images.

| Task | Minimum | One witness, Q = 0 | Misses at that budget, ascending from 0 | Misses at that budget, greedy | First complete ascending length | Greedy length |
|---|---:|---|---:|---:|---:|---:|
| Detect | 3 | 19, 94, 111 | 25 | 0 | 29 | 3 |
| Identify | 5 | 17, 31, 61, 77, 122 | 1,082 | 2 | 45 | 6 |

Greedy maximizes newly distinguished class pairs with ties broken by smaller address. The [direct C++ scan](scan.cc) scans addresses in ascending order, regroups the actual eight-byte words and verifies all greedy choices and both 820-row tables. It also reproduces the exact 3,718 logical failures in the serial cohort.

### Why four inputs cannot identify all classes

Four obligations on the original image suffice to set a lower bound. Their zero-based case numbers in [the row dictionary](recordings/four/index.json) are (286,755), (0,299), (0,43) and (0,1). The corresponding sets of separating addresses are disjoint. Each repeats every 128 inputs. They contain 16, 16, 32 and 32 residues. The last three already prove the detection minimum.

A four-input diagnostic would have to spend exactly one input in each set. Twenty more obligations, also checked over the full domain, rule out every one of the 16 × 16 × 32 × 32 = 262,144 combinations. The [standalone reader](minimum.py) checks each predicate for periodicity first. Generalizing the periodicity to the entire matrix would be an error.

The fractional covering problem has optimum **four**. The packing gives the lower bound. Assign half a unit to each input in the distance-two row below. Every obligation receives at least one. Rounding the fractional optimum to the nearest integer cannot find the identification cost.

## One bad observation

If two codewords differ in d symbols, correcting e arbitrary substitutions with s known erasures requires d ≥ 2e + s + 1. Otherwise an adversary can erase up to s differences and split the rest between the two possible origins, generating the same corrupted observation. Conversely any two words consistent with the received sequence could differ at no more than 2e + s positions. This proves the condition without assumptions on the distribution of corrupted bytes.

| Required distance | Exact number of transactions | One witness, Q = 0 | Distinct class pairs at that distance |
|---|---:|---|---:|
| 1 | 5 | 17, 31, 61, 77, 122 | 271 |
| 2 | 8 | 17, 26, 53, 61, 77, 94, 109, 127 | 222 |
| 3 | 12 | 21, 23, 24, 37, 52, 55, 58, 59, 77, 83, 86, 95 | 210 |

The four disjoint sets each need d hits, so eight and twelve are necessary. Each symbol comes from the archived simulation. The [decoder](decode.py) checks all clean words and all allowed erasure patterns, including 60,192 two-erasure trials at distance three. At every one of 10,944 class-position combinations it tries a symbol from a closest rival and an unseen symbol. Of the rival symbols, 4,691 change the response. The other 6,253 leave the original codeword intact.

**Known failure outside the model.** On the original image, start in the healthy class and replace the symbols at 24 and 77 with their values for case 1. The resulting word lies one change from case 1 at address 83. A decoder assuming at most one bad symbol chooses the wrong class. The exchanged image has a separate [witness](decoding.json). Reject this interpretation whenever the channel assumptions are unverified.

## Two stopping policies

The [prediction of one order achieving both clean minima](prefix-plan.md) failed. A single ordered list can have detection and identification stopping times **(3,6)** or **(4,5)**, never (3,5). Both lists below attain every higher distance optimum. There is no need to restart between the two decisions.

| Policy | First eight input addresses | First full detection | First full diagnosis |
|---|---|---:|---:|
| Detect early | 79, 82, 95, 45, 48, 87, 53, 127 | 3 | 6 |
| Diagnose early | 13, 17, 95, 125, 123, 62, 29, 115 | 4 | 5 |

For the impossibility, any successful detection triple must choose one member of each of the last three disjoint sets. Applying 31 necessary periodic tests leaves 269 residue triples. Of the two additional inputs one must hit the first disjoint set. Allow every residue for the last input, including repetitions. The [44 further constraints](order.json) rule out each of the 269 × 16 × 128 = 550,912 extensions. Permuting those last two inputs has no effect. We use only necessary constraints here. An omitted obligation could only reduce the possibilities.

### Every achievable distance

For any integer **2 ≤ d ≤ 8,192**, the exact minimum is **4d distinct inputs**. For a larger d no list of distinct inputs suffices. One disjoint obligation has only 16 × 512 = 8,192 eligible addresses.

The construction uses 512 disjoint blocks of 128 addresses. Each picks 64. Use the chosen order in the first block, then the common repeat order translated by 128 times the block index. The [second C++ reader](order.cc) evaluates both orders on all 208,380 class pairs. It recomputes the eight-byte differences in each block and checks every multiple of four from eight onwards, carrying the actual surplus for that pair through each join. It checks the first four after every join too. The order in the first block can differ because the two sets are identical and the checks after the first block depend only on counts. This argument never assumes that every response pattern repeats with period 128. Between stops, monotonicity preserves the lower bound and four disjoint sets force the attained minimum distance to be at most the integer part of n/4.

One clarification to the registered prediction matters here. For original-image cases 13 and 36 the two eight-byte vectors tie if and only if A = Q. The 256 equalities have addresses 257 Q. This means **at most** one tie per block of 128. Exactly half of the blocks have none. Both orders include 128 of those ties and distinguish this pair at 32,640 of the 32,768 inputs. The reader counts those equalities directly.

The schedule generator writes operands and guaranteed stopping information. Each row is one conditional digital test. A board would also need independently verified commands, clocks, readback and a stable intervention. The demonstration decoder uses the short witnesses in the distance table, which are different orders. Keep the explicit addresses in each file.

## Replay

Python 3.12 or later suffices for the short proof and decoder. Add a C++17 compiler for the address-by-address scan and the complete prefix checks. Choose a fresh directory for each scan. No optimizer service or network access is needed.

```sh
p=fpga.stopped.sites.pairs
f=fpga/stopped/sites/pairs
python3 -IB "$f/minimum.py"
python3 -IB "$f/minimum.py" --raw build/scan-pairs
python3 -IB "$f/prefix.py" --verify
python3 -IB "$f/prefix.py" --policy diagnose --count 64 --csv build/early.csv
python3 -B -m "$p.decode"
python3 -B -m "$p.decode" --mode four --distance 3 --template
python3 -B -m unittest -v "$p.test_minimum"
```

To use a local simulation, set each `observed` field of the decoder template to sixteen lowercase hex digits in address order 6 through 13 or leave it null for an erasure. Run `python3 -B -m fpga.stopped.sites.pairs.decode --input FILE` with the same mode and distance. Keep only the model's complete equivalence class as an interpretation.

The original search can be repeated with `python3 -Bu -m fpga.stopped.sites.pairs.fit`. It uses exact sets of separating inputs, preserves multiplicity for scoring, removes supersets and takes one representative of each nondominated response pattern for ordinary coverage. The explicit higher-distance witnesses bypass that reduction. To build a new Boolean search for twelve inputs use `--model 3` and a compatible SMT solver. The reported bound is verified directly from the witness, independently of solver output.
