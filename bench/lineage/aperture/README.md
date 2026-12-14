# Does the register capture the predicted bit?

The [two-model screen](../pulses/) gives two guarded subtraction comparisons. We [froze three readout predictions](https://github.com/nazeeh111/Silicon-Verdict/commit/a2b5ef13737a49b267cca6aff331ce078c546c84) at their six period midpoints. The [plan](plan.md) and [input records](inputs.json) specify a reduced electrical simulation. There are no observations from programmed boards or manufactured samples here.

## Why the original run has no score

The last 2.5 ns preparation pulse still had half a nanosecond to run at the start of the clock check. The [first wide control](https://github.com/nazeeh111/Silicon-Verdict/tree/7c8e902a2f51cb5d83cff955a0c1f7455c495b29/audit/transient/reports/aperture) contains 11,556 time points per arm. Each input has three falling edges after the final command. All 122 register clocks in each arm fail the same gate. Every measured high and intervening low clears its directional width test, and both four-bit vectors end at the expected values. Neither endpoint vector is evidence for this protocol.

The [revised experiment](prime.md) changes a single falling edge and restores the original byte digest when the change is undone. All 30 input files were [frozen together](https://github.com/nazeeh111/Silicon-Verdict/commit/4cc22548728a72e994e9fb0628e389994393a1f4) before opening any voltage trace. The [waveform audit](continuity.md) checks the paired initialization signs, each clock width, the preload bracket, all saved samples of the final nanosecond and unintended changes of stored bits. The original and revised trials cannot be pooled.

## What is scored

Use two copies each of direct subtraction and the alternative. A is zero. The four digits are bit 7 of Direct 1, Direct 2, Alternative 1 and Alternative 2, in that order. Each rule answers the same question at the same clock setting. The arrival rule uses the compensated STA arrival without setup or the shared 250 ps allowance.

| Alternative | Corner | Pulse spacing (ps) | Guarded threshold | D arrival | All new |
|---|---|---:|---|---|---|
| Prefix, B 0→2 | Fast | 1404.9375 | 0011 | 0011 | 1111 |
| Prefix | Typical | 1991.087 | 0011 | 0011 | 1111 |
| Prefix | Slow | 3032.4335 | 0011 | 0011 | 1111 |
| Graph, B 8→0 | Fast | 1302.017 | 1100 | 0000 | 0000 |
| Graph | Typical | 1836.35 | 1100 | 1000 | 0000 |
| Graph | Slow | 2769.6975 | 1100 | 1100 | 0000 |

For each stimulus and corner there are five inputs. An 8 ns control is repeated with an all-high initial guess. The primary period is repeated with a tighter timestep and tolerance. A separate stress run removes exactly 250 ps. The score uses neither replacements for bad trials nor a best pulse chosen after inspection. An absent condition withholds the aggregate. A failed control or disagreed bit excludes that cell from successes, leaving the denominators at six cells and 24 bits.

## Model boundary

Each reduced circuit retains 122 registers, distributed signal and clock RC, retained mutual capacitance and the effects of omitted connections as grounded loads and typical pin capacitances for that corner. Prefix has 1,026 cells with 8,866 transistor calls. Graph has 1,003 cells with 8,606 calls. The two netlists use different lane subsets of the same routed macro. Each trial records 249 signals. Earlier tests of the separate feedback macro demonstrate why the external clock path cannot be assumed. No carrier, package, measured variation or readback calibration is included here.

## Replay

```sh
python3 -m bench.lineage.aperture.predict
python3 -m unittest discover -s bench/lineage/aperture -t . -v
python3 characterization/library.py --fetch
python3 -m bench.lineage.aperture.decks --fetch
python3 -m bench.lineage.aperture.prime
```

The first two commands are offline. The last three bind the public IHP libraries, held netlist and nominal parasitics, generate all 30 model inputs, and independently decode the pin voltage commands before any simulation. The [Linux workflow](../../../.github/workflows/reproduce.yml) uses stage `transient-prime` for the revised trial and `transient-aperture` for the invalid clock sequence, corner `ff`, `tt` or `ss` and readout `wide`, `initial`, `center`, `fine` or `shift`. Each run simulates both alternatives. The [checker](records.py) binds the simulator build, input scripts, calibration pilot, time-series chunks and selected output fields. It reconstructs both waveform readings from each raw record.
