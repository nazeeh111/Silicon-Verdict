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

## Captured bits in the reduced model

All 30 repaired traces qualify under both the specified rule and the stricter waveform check. The six primary vectors agree bit for bit at the two numerical settings. The order in each matched pair is also unchanged. The greatest crossing movement from using the tighter integrator is 2.202 ps. With the DC hint the largest shift is below 0.001 ps. All 62,220 internal pulse-width checks pass. The 388,989 time points contain 96,858,261 individual voltages. The [checked measurements](repaired/outcomes.json) have simulation status only.

| Model at the six registered midpoints | Exact four-bit vectors | Correct bits |
|---|---:|---:|
| Guarded threshold | 3 / 6 | 19 / 24 |
| Compensated D arrival | 4 / 6 | 22 / 24 |
| All new | 2 / 6 | 17 / 24 |

| Circuit | Fast | Typical | Slow | Separate stress at 250 ps shorter, all corners |
|---|---|---|---|---|
| Prefix | 0111 | 0011 | 0011 | 0011 |
| Graph | 0000 | 0000 | 1100 | 1100 |

The two direct copies disagree in the [fast Prefix trace](https://github.com/nazeeh111/Silicon-Verdict/tree/7f4acb90ee1f1fd796a127fe9b08c76c343a9fa2/audit/transient/reports/aperture). D reaches half supply about 18.03 ps before the local clock at lane 2, yet Q stays at zero. D leads by 95.87 ps at lane 7 and Q becomes one. The faster alternatives both capture one. A half-supply crossing by itself does not fix a stored value. Graph at typical conditions also defeats the arrival rule, with both direct lanes capturing new. Every shortened case separates in the guarded direction, a predeclared sensitivity with one numerical setting. It supplies no new primary success and no evidence that subtracting a fixed allowance generalizes.

The [four new probes](../capture/plan.md) use different operand changes or bits. Neither these six selected cases nor the 24 correlated bits are independent measurements of devices, clocks or operating yield.

## Published records

The [invalid clock run](records/index.json) contains nine paired jobs. Both readers reject all 18 waveforms. Each has the extra external falling edge and the same defect at all 122 internal clocks. The absent 12 auxiliary records get no credit. The [corrected index](repaired/index.json) identifies all 15 paired jobs. Each run has a JSON receipt in the matching corner and condition directory. Use its pin.commit to retrieve the full public evidence tree, including every voltage block. Each archive is verified against its original run, simulator and deck.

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

To recompute the summaries offline use the first two commands. To recover the complete raw archives, add the last two. These transfer large waveform files and make two independent readings of each trace. For a checkout whose Git objects include the public evidence, substitute `--raw` for `--fetch`.

~~~sh
python3 -m bench.lineage.aperture.records
python3 -m bench.lineage.aperture.records --prime
python3 -m bench.lineage.aperture.records --fetch
python3 -m bench.lineage.aperture.records --prime --fetch
~~~

## Inspect the waveforms

[Open the registered cases](https://nazeeh111.github.io/Silicon-Verdict/register/) or open the [local page](../../../docs/register/index.html) offline. It contains 120 traces of local clock, data and Q across all 30 repaired runs. Each lane's origin is its own second rising half-supply crossing. The slider selects actual samples within 1.2 ns on either side. The plot rounds time to 1 fs and voltage to 0.1 mV. The download includes all four lanes of that case. The [crossing table](../../../docs/register/crossings.csv) retains times, the printed inputs' period, the stored bit and links by evidence commit. A D transition before the displayed range remains in the table.

Run `python3 -m bench.lineage.aperture.window` to check against the published summaries, or add `--fetch` to recreate every displayed sample from the full Git archives. Run `node test/register.cjs` for a separate count of every bit and check of each clock time.
