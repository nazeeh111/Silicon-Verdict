# When should a digital diagnosis stop?

An instrument returning healthy arithmetic can stop after **three probes**, even though some other cases require five. With a known lost response those two bounds become **four and six**. In this experiment the next probe depends only on the arithmetic words already returned and the erasure flag. It works across two configurations without being told which one is in use.

This is an in-sample result on [two simulated FPGA images](../recordings). The [initial prediction](plan.md) of four probes for every clean case failed. The later [healthy-stop and total-cost predictions](stopping-plan.md) are separate. The evidence does not establish a physical fault rate, a safe operating point or a device diagnosis. A failed hardware control requires review.

[Formal depth argument](lower.md) · [Machine-readable results](study.json) · [Mapping transfer protocol](transfer-plan.md) · [10,318 simulated serial paths](live/) · [Test on remapped logic](remap/) · [Stop at the first bad slow trial](remap/edges/)

## Try the controller

Run from the repository root with Python 3.12 or newer. This example supplies healthy arithmetic. To exercise a lost transaction, replace one response with `None` and keep querying. An unanswered query still spends its address.

```python
from fpga.stopped.sites.pairs.adaptive.controller import Library

bank = Library()
s = bank.session("healthy")
while (x := s.query()) is not None:
    a, q = x % 256, x // 256
    s.consume(x, bytes([(21 * a + 25 * q) % 256]) * 8)
print(s.spent)  # [79, 83, 94]
print(s.finish("four"))  # all indistinguishable labels
```

An unknown branch, wrong probe, second loss or inconsistent final configuration raises an error. A fixed list can end without a decision. Always call `finish` to resolve the known configuration. Treat any error as abstention. Never apply this simulator's intervention controls to a board.

## What is counted?

Each image has one healthy entry, 41 shared primitive inversions and 820 unordered pairs. Each intervention stays fixed across the transaction history. Each query sets A and Q and observes eight arithmetic bytes. The diagnostic unit is a full response function on all 65,536 inputs. There are 486 in the original and 426 in the exchange. Equal functions within an image are one class. The 1,724 intervention labels are a second descriptive weighting. Neither weighting is a probability model.

The table counts probes over 912 classes. The controller stops as soon as there is at most one class per image. The healthy column gives the two lengths on the common healthy transcript. Every loss column uses the worst position **for each class**, including the option of no loss. A missing sum means at least one class can be unresolved. The shortest and identification-first lists end after their fifth address, even after an erasure. Greedy recomputes the greatest separation of surviving same-image pairs over unspent inputs. For an exact tie it uses the lowest input.

| Common policy | Healthy clean / loss | Worst clean / loss | Class sum clean / loss | Label sum clean / loss | Unresolved with loss |
|---|---:|---:|---:|---:|---:|
| Minimum sum | 4 / 5 | 5 / 6 | 1,942 / 2,854 | 3,449 / 5,173 | 0 |
| Minimum sum with early healthy stop | 3 / 4 | 5 / 6 | 1,944 / 2,856 | 3,421 / 5,145 | 0 |
| Greedy | 3 / 5 | 5 / 6 | 2,050 / 2,980 | 3,598 / 5,377 | 0 |
| [Shortest list](../minimum.json) | 4 / — | 5 / — | 2,488 / — | 4,452 / — | 348 |
| [Identification first](../order.json), first five | 4 / — | 5 / — | 2,385 / — | 4,063 / — | 440 |
| [Eight-input erasure code](../minimum.json) | 5 / 7 | 7 / 8 | 2,899 / 4,488 | 5,212 / 8,108 | 0 |

The early healthy stop costs two extra transactions on class weighting and saves 28 on label weighting. The optimized tree leaves 236 classes pending after two clean probes, compared with 337 for greedy. Greedy resolves **four more** on the first query. For the two short lists with losses, 342 and 434 classes are ambiguous even given the true image. Six additional classes in each case wait because the other image is unresolved. [All counts](study.json) include both weightings, every budget from one through eight and both images separately.

With the image supplied at the outset, the smallest clean depths are five for the original and four for the exchange. At these depths the minimum class sums are 1,026 and 881. The corresponding known-loss depths are six and five, with sums 1,512 and 1,307. Giving the controller this extra information changes the problem.

### Older orders after five probes

The 440 unresolved cases describe the five-probe cutoff. Continuing the same fixed identification order leaves **314 after six, 112 after seven and zero after eight** with a known loss. Its full worst-loss sum is 4,853 across classes and 8,869 across labels. The [continued-order audit](context.json) checks both masks and byte strings using the full 64-entry blocks. The historical detection-first order needs six clean and eight with a loss, with class sums 2,468 and 4,580 respectively. The repeat block taken alone needs six and eight, with sums 2,658 and 4,754.

### Correction to the stopping plan

The [dated plan](stopping-plan.md) used the word “label” for an individually targeted calculation. The calculation applies to **classes in a known configuration**. For example, original rows 17 and 41 agree on all eight bytes at every input. Neither can be isolated from the other in this model. The [targeted lists](context.json) contain a witness for each class, checked against every member. Given the desired target in advance, one, two or three inputs suffice for respectively 208, 239 and 39 original classes, and 190, 211 and 25 exchanged classes. Selecting a different list for each target is not a diagnosis from unknown responses. The original plan is retained unchanged.

## Exact costs

The [depth proof](lower.md) needs no optimizer. For total cost, let S be the surviving classes from both images. The terminal test allows at most one from each. Let d be the overall remaining budget and h the remaining healthy budget. The value is zero at a terminal state. Otherwise it is infinite at d = 0 or when a healthy class survives and h = 0. If no healthy class survives, reset h to d. For other states use

```text
C(S,d,h) = |S| + min over x of sum over returned words w of C(S[x,w],d-1,h-1).
```

Each surviving class pays for the query. Children partition the state, so each subtree can be optimized separately. Every spent successful query is constant on S. Deleting a constant query preserves all distinctions and saves its cost. Thus considering only splitting queries loses no optimum and automatically avoids repeats. For an untried query only the equality partition of the response on S matters. The response **bytes** are still required when decoding. We use the joint partition over both images so the question and stopping rule can operate without the configuration. All addresses produce 781 distinct joint partitions. The first 128 give only 128 of them.

The [fitter](optimal.cc) scans inputs in increasing order, caching residual problems. Each nonterminal child must pay at least once more per survivor. This lower bound can skip a candidate after a no-worse smaller input has been evaluated. The independent [cost reader](audit.cc) sorts actual words, counts cases that cannot stop on the next probe, visits the least pending first and compares *every* submitted decision after breaking ties. Both start with the compressed digital records and agree on all 915 nonterminal decisions in the four optimized trees. No Monte Carlo or held-out claim enters these finite optima.

To lower-bound the sum of the classwise worst costs with one erasure, erase the first probe of every path. The resulting clean policy has one less transaction available. Its total is bounded below by the corresponding clean optimum. Add the size of the starting population for the spent probe. To attain the bound, replace the lost input by the lowest unused one giving the same partition **on the surviving classes**. At some nodes input 0 has no other globally equivalent query, but 1 suffices locally. Read the replacement using its own words. The erased input and all successful earlier queries are constant on each later branch, so no future splitting query repeats them. Every allowed erasure costs exactly one extra probe on these trees.

### A failure outside the model

For the healthy original at input 79 the response is eight copies of hexadecimal 7b. An unflagged substitution of eight zero bytes immediately reaches the wrong class of 72 labels. This is an arithmetic-channel counterexample. It makes no assertion about the CRC of a damaged frame. Physical timing, transport and control checks remain mandatory.

## Replay and audit

```sh
p=fpga.stopped.sites.pairs.adaptive
python3 -IB fpga/stopped/sites/pairs/adaptive/lower.py
python3 -B -m unittest -v "$p.test_bound" "$p.test_controller"
python3 -Bu -m "$p.study"
python3 -Bu -m "$p.replay"
python3 -Bu -m "$p.context"
python3 -Bu -m "$p.freeze"
python3 -Bu -m "$p.fit"
python3 -Bu -m "$p.audit"
```

The last two commands use separate C++17 programs compiled in temporary directories. They are the slower proofs. The [responses reader](replay.py) independently traverses groups of cases and rechecks 6,384 clean and 15,615 erased paths, including the greedy and fixed baselines. The [query file](choices.txt) lists each nonterminal input followed by its sorted surviving class indices. Each index is assigned by first occurrence in the corresponding image's record order, skipping the private control at row 42. The exchange starts at 486. The [address map](address-map.z) expands with zlib to one little-endian 16-bit representative per address. The two full proofs validate its contents independently.
