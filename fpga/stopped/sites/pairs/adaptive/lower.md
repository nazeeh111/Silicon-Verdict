# What can be proved without fitting a tree?

The [original prediction](plan.md) of a four-probe adaptive diagnostic failed. The following arguments use the complete digital arithmetic channel of two decoded bitstreams and the intervention model defined there. They make no assumption that the input domain is periodic. The [healthy-stop and total-cost questions](stopping-plan.md) were set later.

From the repository root run

```sh
python3 -IB fpga/stopped/sites/pairs/adaptive/lower.py
python3 -B -m unittest fpga.stopped.sites.pairs.adaptive.test_bound
```

The first command reads the compressed [recordings](../recordings) directly, checks their identities and compares all eight arithmetic fields. Row numbers refer to the zero-based order in each image index. Row 42 is the private control, excluded throughout. Equal functions need only one leaf. Different functions in the same image must be distinguished.

## Binary responses hidden in a 64-bit word

| Configuration | Distinguishable functions in the witness | Possible words at every input in the subset | Clean depth lower bound |
|---|---:|---:|---:|
| Original | 17 | 2 | 5 |
| Exchanged | 9 | 2 | 4 |

The [reader](lower.py) includes the row lists. For example, the original subset divides 5 to 12 on 9,216 addresses, 6 to 11 on 3,072, 7 to 10 on 8,192 and 8 to 9 on 45,056. The two words may change with the input. Even a policy that knows the image and chooses every next address after reading the entire history has a binary tree when restricted to this subset. Four probes permit at most sixteen leaves. This also bounds the common policy, since it must succeed on the original. The [fixed witness](../minimum.json) at 17, 31, 61, 77 and 122 separates every class in each image. **The common clean optimum is five.**

## Losing a transaction

If the first answer is erased, a deterministic controller has received no information. It still needs at least five more probes in the worst case. For the converse, immediately replace an erased input x from the five-input witness by x + 128. The reader checks the complete joint equality partition at each of those five replacements over 486 original and 426 exchanged classes. An actual word may change. The replacement must be decoded using the replacement input. It never repeats a spent address. Replay of all five loss positions and no loss establishes **a common optimum of six**, compared with the earlier minimum of eight addresses for a fixed one-erasure code.

The monitor must flag the unusable response. A valid-looking wrong answer can instead route the controller to an incorrect leaf. This proof covers neither an unknown error position nor an evolving intervention.

## The path that returns healthy arithmetic

In the original image the sets of inputs distinguishing row 0 from rows 299, 43 and 1 have sizes 8,192, 16,384 and 16,384. They are pairwise disjoint. Every correct policy must hit all three sets on that path. Thus the healthy transcript costs at least three probes and at least four if the first is erased. This is a lower bound on one transcript, even when a different class survives to a deeper node. Some intervention labels always return healthy arithmetic. Their identities remain unresolved inside the class.
