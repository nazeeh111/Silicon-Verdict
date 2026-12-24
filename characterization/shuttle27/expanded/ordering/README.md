# Change 20 addresses or add 192 reads?

**Both repairs close the same 192 gaps, with different experimental costs.** Preserve the original stimulus when the loads themselves matter. In that case the [minimum supplement](../writes/) uses 192 individual reads before arming. If a diagnostic may change which byte receives each write, we can avoid those reads by changing 20 of 48 private address indices, preserving their frequencies. Fewer changes cannot work under the stated rules.

[Plan](plan.md) · [Frozen selection](https://github.com/nazeeh111/Silicon-Verdict/commit/6be5d6c62df1904c10ceb0f363bc39f61258ce40) · [Transfer prediction](https://github.com/nazeeh111/Silicon-Verdict/commit/e283b672f5c604c65c13ab01ef42de33814439ca) · [Linux comparison](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50689026242) · [Actual simulated bytes](records/) · [Independent checker](reader.py)

[Proof in the diagnostic study](../../../../output/pdf/shared-logic.pdf) · [LaTeX, tables and provenance](../../../../paper/sites/)

## What can change

One slot in the 48-trial schedule names the destination of a single private write. Use the same index modulo 8, 16 or 32 for every block, according to the number of writable Q bytes. A private command may update an unknown but fixed subset of its block's bytes. The target map writes exactly the named byte. The earlier [write model](../writes/plan.md) assumes a correct read decoder, broadcast, data, controls and arithmetic. It does not describe arbitrary defects.

We permuted the original index list. Independent checks against the captured data and commands keep all input bytes, carry transitions, method enables, command counts and final read addresses fixed. The new program changes 20 private commands in each square and 16 per single-tile block after projection. These are not timing-matched trials. We observed 388 changed final data bytes across the same 23,808 read addresses including both scans. Changing the loaded words changes what can switch.

| Rule on the eight blocks | Membership decisions left unresolved | Indices changed |
|---|---:|---:|
| Original order | 192 | 0 |
| Best of 1,024 registered shuffles | 48 | 48 |
| Steepest improving pair exchanges | 0 | 24 |
| Constructed minimum | 0 | 20 |

None of the shuffles closed all gaps. The median left 192 decisions unresolved. The [search](search.py) and its [record](selection.json) include the seed, histogram, full greedy trajectory and all chosen inputs. The exchange heuristic made four more edits than necessary on this instance. The test does not establish a faster circuit, a general search advantage or a lower physical failure rate.

## Why twenty edits are necessary

Use the 32 possible source addresses in the square blocks. For an address to be completely tested, every potential destination must see a distinct write value in at least one trial whose output word can be recovered. Held and added words are recoverable because one can subtract the known modular translation. A bypassed word shows nothing about the former bytes. If any destination remains hidden, flipping just that one membership gives an undetectable error. Conversely the recoverable observations identify the entire subset even for simultaneous errors.

1. Twelve source addresses have incomplete coverage. Each must acquire a new slot. A permutation with unchanged frequencies therefore also removes at least one original slot per deficient source. That costs at least twelve changes.
2. Eight deficient sources occur only once. Their original slots are 17, 19, 21, 23, 25, 27, 29 and 31, counted from zero. Each must move into a distinct slot that exposes all 64 possible byte destinations across the two square assignments.
3. None of those fully exposing slots currently belongs to a deficient source. Its original occupant would already be fully tested. Thus these eight edits are additional, for a lower bound of twenty.

The construction takes one slot from each of eight already covered sources with another fully exposing slot. Put the eight singletons there. Pair the remaining four deficient sources with complementary trials, and put the displaced donor codes into the vacancies. The [independent bound check](minimum.py) recovers the data contrasts from the original recorded preloads and validates this witness on **all eight blocks**, including the six shorter projections. All 2,432 possible private command and destination decisions are then visible.

## A four-tile alternative

We froze the solution on the eight blocks before applying it to two existing four-lane [strip designs](../../../../asic/carryspan/). The [two-strip assembly](strips.json) uses the first reflected pair at 289 and 353 on the expanded digital drawing. The upstream placer checked the four occupied cells. Both strips use the original controls, power gates and a separate carrier. Their geometry overlaps the candidate square positions in the other experiment. They represent a different purchase option. The [dated €1,265 scenario](../) assumes combined billing for four tiles, three kits and shipping. No purchase or site assignment exists.

**The transfer comparison tied.** Both schedules already distinguish all 512 destination decisions across the strips. The planted 84 ↔ 8A swap in hexadecimal changed 12 final bytes on each strip for the original order and 20 per strip after reordering. Counted bytes include both scans. More differing bytes do not imply a higher detection probability. On the two square blocks the same error changed eight and zero bytes respectively under the original order, then eight and eight with the new order. Each result was the same for collapsed logic, functional library inputs and routed gates.

| Per model | Healthy and fault passes | Trials | Received bytes |
|---|---|---:|---:|
| Eight blocks | New order on all blocks, then swapped inputs at both squares | 480 | 33,984 |
| Two strips | Both orders, each healthy and swapped | 384 | 22,272 |

The three models together produced 168,768 simulated bytes. Every trial contains the received private command, three guard statuses, then the repeated final scan. The full controller began with a census of all 1,024 selectors, the fixture ROM and the factory test. The [build records](records/index.json) keep each netlist, receiver adapter, stimulus, compiler input, executable and output identity separate. The [first](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50685223670) and [second](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50687199037) standalone runs each returned identical pin data and logs for all six builds. All 18 executable hashes were distinct. The three runs share the simulator, source inputs and stimulus. We count each study once.

The [notice archive](notices/) retains 36 original compressed job fragments and selected public job fields. The [decoder](rebuilds.py) checks the exact extracts, resolves their model and revision, decompresses every new receipt, log and capture independently and compares them with the [reference](records/). Only the executable SHA-256 changed in each compared receipt. The [report](rebuilds.json) can be regenerated from those fragments alone with the reference present. Offline checks establish consistency of the retained data. Use `--fetch` to check provenance while the job annotations remain available. No public archive contains the simulator images.

## Reproduce

Run from the repository root with Python 3.12. The first two commands need only the standard library. The reader checks all six captures by default. To read just one model, pass its directory, such as `records/routed` under this study. The public comparisons use the GitHub CLI. The offline replay uses the committed records.

```sh
d=characterization/shuttle27/expanded/ordering
p=characterization.shuttle27.expanded.ordering
python3 -B "$d/minimum.py"
python3 -B "$d/reader.py"
python3 -B -m "$p.search"
python3 -B -m "$p.project"
python3 -B -m "$p.archive"
python3 -B -m "$p.rebuilds"
python3 -B -m unittest -v "$p.test_ordering"
python3 -B -m "$p.archive" --fetch
python3 -B -m "$p.rebuilds" --fetch
```

For fresh models use the [carrier prerequisites](../#reproduce). Avoid an existing work directory. The manual carrier workflow accepts `plan=expanded` for the full comparison or `plan=ordering` for only the transfer study.

```sh
p=characterization.shuttle27.expanded
for model in ideal cells routed; do
  dir="build/tt560/comparison/$model"
  python3 -Bu -m "$p.simulation" "$model" "$dir" --fetch --native
  python3 -Bu -m "$p.ordering.simulation" "$model" "$dir" --fetch --native
  python3 -B -m "$p.ordering.archive" --compare "$model" "$dir"
  python3 -B -m "$p.ordering.contrast" "$dir"
done
```

## Why the executable hashes matter

Two local builds of the ideal strips produced 24,598,702 and 24,598,754 bytes. An exploratory comparison restricted to names containing `_0x` left 195,187 unequal lines. The [stricter check](image.py) recognizes the observed Icarus label families including the array reference in the output task, preserves quoted strings and retains every numeric delay and literal. It numbers each distinct hexadecimal suffix on first occurrence. This keeps repeated references and separate identities distinct. It refuses unrecognized long hexadecimal forms. The two sequences then agreed at all 23,085,622 bytes, including 609,164 occurrences of 235,321 labels.

That finding is specific to this pair. It establishes a text comparison after a specified relabeling. It cannot identify the reason for any historical Linux digest difference. Keep both the exact hashes and the functional test. After the fresh-build loop, repeat the ideal strip run on the same host.

```sh
python3 -Bu -m characterization.shuttle27.expanded.ordering.image \
  build/tt560/comparison/ideal/strips --repeat build/tt560/strip-repeat
```

To read both finished directories without executing either image again, substitute `--inspect` for `--repeat`. Use only local builds with the same tool installation. Paths inside the executable participate in the comparison and the checker publishes no path text.

No macros have been assigned, fabricated, programmed or measured in this study. Keep signoff, spending and fabrication on hold.
