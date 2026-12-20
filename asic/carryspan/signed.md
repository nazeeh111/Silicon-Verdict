# Minimum signed operand sets for a two-edge carry test

**Result.** On both held-out routing variants, the sign rule exactly defined the paired cofactor support at all 3,072 modeled endpoints. The earlier strict test found no joint input at 1,835 of them. All six reports from a second host agreed byte for byte. This test covers previously unscored paths on known designs. It establishes neither an unseen-program result nor a manufactured timing limit.

[Forecast](https://github.com/nazeeh111/Silicon-Verdict/commit/f5ab9e97438ff4145620f250f3d4636cd0bd855e) · [Signed timing extraction](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50602732126) · [Trial lock](https://github.com/nazeeh111/Silicon-Verdict/commit/7a0d2011405a67de5f3ab404c476f5c7c35fd61c) · [Population test](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50605137318) · [Full bank test](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50605159288) · [Read results](records/coverage/result.json)

## Why so few words suffice

At the arithmetic pin, require a chosen direction of transition. The low-order bits of A XOR Q must form a [specified pattern](side-results.md#the-sign-test). Each extra bit in a requirement halves its input class. Any two classes are disjoint or one contains the other. Remove any class that already contains a required smaller class. The remaining classes are disjoint, so each requires a different trial. Choose its representative by filling the free upper bits with zero. The resulting list meets the lower bound. There can be at most 33 such classes for a 32-bit word, indexed by its first zero or all ones. This cap follows from the arithmetic rule itself.

For a common Q, pool the required classes across all lanes. For private Q, pool them by lane and run the separate lists side by side. Pad a shorter list with its first representative. The longest list is the exact minimum for private words in this sign model. These counts apply separately to rising and falling launches. Each list covers the union of all three corners. The [small exhaustive tests](test_cover.py) check every subset of requirements through four bits and every two-lane assignment through two bits.

## What the held-out comparison tested

The [unmodified layout records](../carryline/records/repair/) and an electrical defect were known. The signed tables and the internal input masks were evaluated in sequence. First we froze the arithmetic rule. We then extracted directions and committed a command sequence **before scoring the internal gate conditions**. The two layouts differ in lane assignment, with a synthesis fanout target of seven. One still had eight loads on fanout440/X. We retained that adverse result at every corner.

At bit 31 each layout admitted a common paired broadcast in three of its six sign and corner combinations. Each of the other three required both FFFFFFFF and 7FFFFFFF. Under the registered stable-side rule, 12 of 48 high-bit pairs per layout still lacked a witness. The cofactor test [checks each changing side input](masking.md) in ideal Boolean logic. It cannot measure a narrow pulse inside a cell.

| Layout | Paired cases | Signed endpoints missed by 104 inputs | Broadcast trials | Private trials | Simulated transactions | Fanout fault |
|---|---:|---:|---:|---:|---:|---|
| [carryflipseven](records/coverage/observed/carryflipseven-banks.json.gz) | 1,536 | 189 | 40 | 27 | 134 | Yes |
| [carryflipspace](records/coverage/observed/carryflipspace-banks.json.gz) | 1,536 | 187 | 36 | 24 | 120 | No |
| [carryflipspan](records/coverage/observed/carryflipspan-banks.json.gz) | 768 | 102 | 37 | 26 | 126 | No |
| [carryflipsquare](records/coverage/observed/carryflipsquare-banks.json.gz) | 1,536 | 190 | 40 | 25 | 130 | Yes |
| [carryseven](records/coverage/observed/carryseven-banks.json.gz) | 1,536 | 213 | 43 | 30 | 146 | No |
| [carryspace](records/coverage/observed/carryspace-banks.json.gz) | 1,536 | 216 | 42 | 31 | 146 | No |
| [carryspan](records/coverage/observed/carryspan-banks.json.gz) | 768 | 162 | 47 | 35 | 164 | No |
| [carrysquare](records/coverage/observed/carrysquare-banks.json.gz) | 1,536 | 209 | 43 | 30 | 146 | No |

One case fixes the lane, result bit, direction and corner. Each trial costs one arithmetic and one bypass transaction. The simulator tested both trial lists, for twice the sum of those columns. Across all layouts 1,112 transactions checked 43,176 readout bytes on each of two implementations. The functional alias and actual routed gate netlists returned the same bytes. There is no ASIC delay in this functional test. The [separate Linux replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50605188453) also repeated the earlier 5,327 gate examples.

The private schedule requires more writes. Even on the held-out pair alone, the 57 private trials require **10,032 modeled bus clocks** at 88 clocks per transaction. The 83 broadcasts use **9,960** at 60. The three reset edges, all writes, four held edges and every read byte count. The [mixed schedule](hybrid.md) addresses this tradeoff and checks the lower bounds. Wall time and energy remain unknown.

## Reproduction

Use Python 3.12 or later. The first four commands use retained data. The final commands retrieve source trees, recompute pin tests and replay the routed Verilog. They need the pinned PDK and OSS CAD tools and fresh destination directories.

```sh
python3 -B -m asic.carryspan.schedule
python3 -B -m asic.carryspan.sidecheck
python3 -B -m asic.carryspan.outcome
python3 -B -m unittest -v asic.carryspan.test_cover asic.carryspan.test_sidecheck
python3 -B -m asic.carryspan.schedule --fetch
python3 -B -m asic.carryspan.stimulus seven --fetch --out build/coverage-repeat
python3 -B -m asic.carryspan.outcome --fetch --local build/coverage-repeat
python3 -B -m asic.carryspan.scheduled --fetch --out build/coverage-banks
```

Each archived pin record stores four input bitsets per endpoint in order of forecast, pin directions, strict side inputs and cofactor test. Bit zero corresponds to the first broadcast. Private trials follow the entire broadcast list. The result reader checks the bitsets against addition and reports missed and extra hits, along with the number of uncovered endpoint pairs. Keep representative sampling separate from these targeted commands.
