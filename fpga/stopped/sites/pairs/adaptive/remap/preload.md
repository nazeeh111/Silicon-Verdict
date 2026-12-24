# A common test across four FPGA implementations

The [registered repair test](preload-plan.md) revisits all four simulated images. After an implementation changes, calibrate its response dictionary again. In these data a short list trained on two images could finish on a healthy response even when a remapped gate inversion changed the arithmetic elsewhere.

**Six fixed probes are necessary and sufficient for clean identification in all four calibrated images.** Eight suffice with one known loss. Twelve suffice with one unknown substitution. Both error-tolerant costs are minimum. The tests here are for complete eight-byte response functions under persistent single and paired inversions. Class multiplicity is retained. No address set separates identical functions.

## Does only the preload need to change?

We kept the old A values in the same order. Every probe in a list used the same Q. We tried every Q from 0 to 255. There are 486 and 426 response classes on the development pair, and 453 and 397 on the two remaps. A distance of zero means there is a tie in at least one image. Distance one allows clean identification. Distance two allows one flagged loss. Distance three allows one wrong symbol at an unknown position.

| Fixed A list | Inputs | Worst distance at Q = 0 | At Q = 1 | Best over Q | Number of preloads reaching that best |
|---|---:|---:|---:|---:|---:|
| First five-input witness | 5 | 0 | 0 | 0 | 256 |
| Identification-first prefix | 5 | 0 | 0 | 0 | 256 |
| Former one-loss code | 8 | 0 | 1 | 1 | 128 |
| Former one-substitution code | 12 | 0 | 2 | 2 | 128 |

The clean eight-probe prediction held. The stronger loss guarantee failed. The [4,096 list evaluations](orders.csv) show the minimum distance, tied pairs, unresolved class count and healthy detectability per configuration. The [1,024 full operand rows](rows.csv) include every possible A for each Q. At Q = 0 the remapped exchange has 370 transcripts for 397 classes, including 27 tied pairs. Changing the length of an A-only list cannot break those ties.

## Let both operands vary

Input number x means A = x mod 256 and Q = floor(x / 256). These are three **separate** [lists](fixed.json) selected using all four images. They are feasible designs for this digital model. Their cost is a worst-case number of transactions, with a known configuration for interpreting the answers.

| Required distance | Minimum count | One fixed set of input numbers |
|---|---:|---|
| 1 | 6 | 269, 279, 301, 311, 316, 346 |
| 2 | 8 | 31, 307, 541, 828, 8283, 8973, 8980, 9006 |
| 3 | 12 | 26, 343, 381, 827, 8237, 8476, 8493, 8718, 8991, 9010, 9054, 9087 |

**Upper bounds.** The [plain Python checker](fixed.py) reads each column archive, checks its digest, reconstructs the classes and compares every pair within an image for all three lists. Across the four images there are 389,364 such pairs. The distance counts unequal complete responses. Two codewords separated by at least d positions have disjoint sets of observations after any combination of e unflagged substitutions and s known erasures with 2e + s < d.

**Lower bounds.** Four specific same-image pairs have disjoint sets of distinguishing residues modulo 128, with sizes 16, 16, 16 and 32. All 512 copies of each residue predicate are checked against all input bytes. Each pair needs at least d distinguishing addresses, giving a lower bound of 4d. This is tight for the two error-tolerant lists.

For a list of five there must be one question from each of those four sets. That leaves one unrestricted question. For every one of the 131,072 choices of four residues the checker intersects the distinguishing sets of all remaining unsatisfied pairs among 39 further witnesses. The intersection is always empty. This argument even permits repeated residues and the fifth address to have a different preload. A shorter successful list could be padded to five, so none can succeed.

**Search and validation.** We computed full-domain sets on which each pair disagrees. Removing duplicates and sets that contain a stricter requirement leaves 603 requirements. Among them 330 are exactly periodic modulo 128. The lower certificate uses only the 43 named pairs and checks their periodicity directly. A cardinality search on the Q = 1 slice gave a clean six-probe witness. For distance two and three, the four disjoint blocks must each receive exactly d questions at the lower bound. We searched multisets of residues within the four blocks, then assigned distinct addresses that met every remaining requirement. Z3 4.15.5 helped find witnesses. The checker uses no solver or search output beyond the fixed lists and example pairs.

## Reproduce

From the repository root run the standalone proof, then the two independent constant-preload sweeps. The first sweep counts matches in parallel bit planes. The second uses a C++17 compiler to compare each pair directly and to sort full operand rows.

```sh
python3 -IBu fpga/stopped/sites/pairs/adaptive/remap/fixed.py
p=fpga.stopped.sites.pairs.adaptive.remap
python3 -Bu -m "$p.preload"
python3 -Bu -m "$p.preload_check"
```

This comparison fits known simulations. It is separate from the [untouched initial mapping predictions](../transfer-plan.md) and the [serial follow-up](guard-plan.md). It provides no guarantee on another synthesis, an arbitrary hardware fault mechanism or a fabricated chip.
