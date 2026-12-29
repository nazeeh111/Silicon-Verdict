# Can the control pass when the adders split?

**The bypass can be slower than both arithmetic targets.** That invalidates a particular interpretation of a short pulse. A digital test may load, toggle and read the intended bits correctly even though the bypass would miss setup at the proposed arithmetic interval. A passing bypass at some longer interval answers a weaker question.

[Comparison fixed before solving](https://github.com/nazeeh111/Silicon-Verdict/blob/41eb4f566b11c7f167a8ed58ed3ff33e734b7b2f/bench/carrytile/orders/control-plan.md) · [Results including the higher-bit comparison](controls.json) · [Later bypass clocks](retiming.json) · [Pin records](controls-demo/) · [Original arithmetic objective](README.md)

The study is retrospective. We had seen the arithmetic schedule, control summary and some bypass peaks. The model uses the unfilled layouts and the two original 25 ps allowances. It has **no measured device data**. Every setting below is hypothetical. HOLD for hardware use.

## A test with a clean control

Start from the same logical input in both layout orders. In each layout, find an integer number of picoseconds that meets setup for the faster nominated arithmetic pin and misses it for the slower one. Require a reversal between the two orders and visibility of all four individual retention faults. Repeat with a bypass command at the same nominal request. Each delivered interval can move independently by up to 25 ps. Static threshold errors can each reach 25 ps.

* **Control** also requires setup on the unrestricted paths from registers other than the carry source and from the carry source to the nonmeasurement registers. That condition leaves the results unchanged on this panel.
* **Targets** adds setup on both nominated bypass pins in each order. The bypass word replicates the new bit value independently per lane. This gives the same transition and destination as the nominated sum bit.
* **Word** requires setup for every one of the 64 bypass data paths per layout. A correct observed word alone cannot prove all 64 captures. Only the two nominated bits are guaranteed to distinguish retention.
* **Taps** further requires every tap to meet setup. No positive solution remains at either clock budget. Late taps are intentional observations, so this is a diagnostic limit. We also count how many stages should have arrived, allowing ambiguous counts.

Each cell gives the exact fraction of all 2⁶⁵ operand and carry triples after reoptimizing. “One” reuses a single request across both layouts. “Two” allows a different request for each layout. Neither clock adapts to the input. The bypass uses the arithmetic request for its own layout in both budgets.

| Low bits | Corner | Arithmetic, one | Targets, one | Word, one | Targets, two | Word, two |
|---:|---|---:|---:|---:|---:|---:|
| 0 | Fast | 1/2048 | 1/2048 | 1/2048 | 1/2048 | 1/2048 |
| 0 | Typical | 1/2048 | 1/2048 | 1/2048 | 1/2048 | 1/2048 |
| 0 | Slow | 1/16 | 5/8192 | 5/8192 | 5/8192 | 5/8192 |
| 8 | Fast | 1/4 | 0 | 0 | 1/4096 | 1/4096 |
| 8 | Typical | 1/4 | 1/512 | 1/512 | 2049/262144 | 1/512 |
| 8 | Slow | 1/4 | 1/512 | 1/512 | 65539/8388608 | 1/512 |
| 32 | Fast | 1/4 | 1/4294967296 | 1/4294967296 | 1/2147483648 | 1/2147483648 |
| 32 | Typical | 1/4 | 1/4294967296 | 1/4294967296 | 1/2147483648 | 1/2147483648 |
| 32 | Slow | 1/4 | 1/4294967296 | 1/4294967296 | 1/131072 | 1/131072 |

At both nonzero widths **none of the 1,992 arithmetic-optimal shared settings retains its original coverage** with the target requirement. At typical and width eight, the first best request moves from 43,932 to 44,978 ps. Requiring all bypass data paths moves it to 45,007 ps. The two new solutions both cover 1 in 512 inputs. In all six nonzero-width cases, adding the requirement that every target exceed bit zero then costs no further coverage under either budget.

## Why the zero-input example fails

For zero operands and starting carry zero at typical, the eight-bit arithmetic windows intersect on 43,932 through 44,192 ps. The following table gives required periods in ps before adding the two allowances. The two bit-zero values are in physical lane order.

| First adder | Control | Bypass bit 0, lane 0 | Bypass bit 0, lane 1 | Largest bypass time | Unrestricted register maximum |
|---|---:|---:|---:|---:|---:|
| Direct | 8035.649 | 44736.446 | 44331.202 | 44956.466 | 56418.408 |
| Neural | 8857.264 | 44855.796 | 44512.064 | 44855.796 | 56576.468 |

The largest nominated bypass time requires a request of at least 44,906 ps. The last arithmetic tick is 714 ps too early. Moving to the most tolerant arithmetic tick, 44,062 ps, still leaves the tightest bypass target short by 843.796 ps. Both the first and the most tolerant arithmetic ticks predict exactly four arrived taps in each layout. That agreement cannot guarantee a successful bypass. At the new 44,978 ps optimum the selected inputs predict five arrived taps in both layouts.

If a separate later bypass is acceptable, the [independent reader](retiming.py) finds the smallest nonnegative delay that preserves the entire original arithmetic optimum. At width eight and typical, it pairs 44,192 with 44,906 ps for target checks, or 45,007 ps for whole bypass setup. This loses the common-clock control. These intervals are conditional on the stated deterministic model. The macro was constrained at 125 ns.

## Reproducible calculation

For each layout, let F and S be the faster and slower nominated times. Let B be the largest additional time required to pass. In femtoseconds the first request is the ceiling of (max(F,B) + 50,000) / 1000. The last is the floor of (S − 50,001) / 1000. If the first exceeds the last, that input is unusable. Sorting a reversed pair would give a false result. We intersect the two ranges for a common request and otherwise search the weighted rectangles.

[The guard solver](guards.py) compares an event sweep with raw pass inequalities. [The independent recount](retiming.py) takes the packed arithmetic periods from the original kit, constructs both sums as integers, derives bypass polarities from the final bits and queries 9,216 independently indexed bypass times. It checks all 180 combinations of width, corner, minimum bit, clock budget and requirement, including exact membership of each selected set. The timing reports themselves are shared. Agreement cannot rule out bias in the delay model.

The [command test](control_demo.py) keeps the two physical preload words and bypass polarities, sets decoder bits 2 and 3 high to reproduce the bypass timing view, and selects bypass with bit 7. The source mux ignores the decoded operands on this branch. Of 636 layout instances across 318 labeled pairs, 307 use changed decoder settings. Deduplication gives 156 distinct transactions per tier. The 117,936 pin bytes comprise RTL, mapped and routed digital simulations. Each gate tier injects 312 retained bits in separate scans. All 156 toggled cases per tier reveal the fault and the 156 held cases per tier remain unchanged. Simulation applies functional clock edges only.

Run these from the project root using Python 3.12 or newer. The first command regenerates the per-bit table from the original OpenSTA replies without rerunning routing. Omit `--raw` to use the checked table.

```sh
python3 -B -m bench.carrytile.orders.reference --raw
python3 -B -m bench.carrytile.orders.controls
python3 -B -m bench.carrytile.orders.retiming
python3 -B -m bench.carrytile.orders.control_demo
python3 -B -m unittest -v bench.carrytile.orders.test_controls
```

With the pinned Icarus tools and mapped cell models available, add `--simulate` to the demo command to regenerate all three pin streams in temporary directories. The public `process-encoded-witness` replay includes this check. Neither the [original kit](kit.md) nor this extension sends commands to hardware.
