# Can the chosen bit stand in for a correct answer?

**In these transistor simulations, 50 of the 229 correct target bits were inside incorrect bytes.** The other 179 were in correct bytes. The counts cover the three short spacings on five input words, both layouts and eight arithmetic lanes. Each lane contributes one decision after combining two numerical settings. Changing the scored output changes the practical value of a correction.

[Prediction freeze](https://github.com/nazeeh111/Silicon-Verdict/tree/13a2979749a63b0a5030a97af8c45654d4c1ef9d/characterization/monitor) · [Plan](plan.md) · [Reading rules](scoring.md) · [400 raw-derived lane rows](records/lanes.csv) · [Results](records/findings.json) · [Independent count](records/recount.json)

The two IHP layouts were already known. We predicted new ngspice responses for an extra write of 1 to address 3, then ran the frozen schedule. No device or lab instrument contributed observations. The rail currents are simulated for the entire bank. All results stay outside physical training and public hardware scores.

## A forecast that admitted too few methods

At each spacing a method had to pass every target bit on five words and both copies. The prediction used the worst static path over those ten cases and removed 250 ps of allowance. A good slow guard was mandatory. All ten word and layout guards passed at 5,000 ps. All 50 conditions passed the clock and control checks.

| Layout | Spacing (ps) | Predicted to pass | Passed on selected bits | Also passed on bytes |
|---|---:|---|---|---|
| Original | 1,695 | Signed | Signed, Direct | None |
| Original | 1,801 | Signed, Direct | All four | None |
| Original | 1,887 | Signed, Direct, Skew | All four | None |
| Exchanged | 1,564 | Binary | Binary, Signed | Binary |
| Exchanged | 1,731 | Binary, Signed | Binary, Signed, Direct | Binary |
| Exchanged | 1,900 | Binary, Signed, Direct | All four | Binary, Direct |

**Zero of six exact predictions held.** At least one additional method passed in each simulation group. Direct first passed before Binary in the original layout. The opposite held in the exchanged layout. This was the only strictly reversed pair on the discrete grids. The two fastest groups each contained two methods. The test cannot identify a unique fastest design. Each layout has its own spacings, so the first passing index has no common time scale across layouts. Applying the same predictions to bytes is a diagnostic with one exact match.

## Forecast accuracy and the cost of choosing

The offset fit used 44 prior bit observations per method. The evaluation leaves out the calibration word and scores four other words on the same gates. For lane error, count both copies separately, giving 192 decisions. For selection, use the single frozen choice per layout, fail a word and spacing if either copy fails, then subtract the lowest failure count for any fixed method in that layout. Sum those differences across layouts. There are 24 word and spacing decisions in all.

| Rule | Original / exchanged picks | Bit errors | Excess bit failures | Byte errors | Excess byte failures |
|---|---|---:|---:|---:|---:|
| No adjustment | Signed / Binary | 54 | 0 | 54–55 | 0 |
| Nominal | Signed / Binary | 11 | 0 | 35–36 | 0 |
| Fitted | Signed / Signed | 4 | 0 | 40–41 | 4 |

The fit made seven fewer bit errors than the nominal rule. **Both rules tied the best fixed choice on bits.** Scoring the same forecasts against whole bytes adds five errors under either completion of the withheld label. The extra four failed choices come from selecting Signed on the exchanged layout. No claim about new designs, other processes or physical speed follows.

| Fixed method | Original bit failures | Exchanged bit failures | Original byte failures | Exchanged byte failures |
|---|---:|---:|---:|---:|
| Direct | 0 | 2 | 4 | 4 |
| Signed | 0 | 0 | 3 | 4 |
| Binary | 1 | 0 | 5 | 0 |
| Skew | 0 | 2 | 8 | 3 |

### One uncertain value, one definite error

For `w03035-3` on exchanged lane 13 at 1,564 ps, the two solver settings disagree on bit 6. The same disagreement occurs on the matched control write. The registered reading withholds both full values. Only the private write enters the score. The ranges above leave its byte outcome free.

A separate check after scoring uses the implication that a correct byte must have a correct target. Both settings give 1 for bit 3 of this lane. The expected value 241 has a zero there. The exact byte remains uncertain but it must be wrong. This additional constraint gives 54, 35 and 40 byte errors respectively. It changes neither the paired difference nor any choice cost.

### Controls and replay

The low spacing and its matched control write gave identical arithmetic readouts under the consensus rule on 80 paired lanes, including the unresolved value. In all 20 pairs of whole-bank model integrals the private value was lower. The signed differences ranged from −408,236 to −31,412 aJ. Data pin switching also differs. These numbers cannot isolate the cost of a particular arithmetic lane or monitor circuit.

Run these from the repository root. The standalone checker reads the frozen schedule and sampled voltage triples, calculates the expected arithmetic using a closed form, and enumerates both assignments of the missing outcome. The full reader separately checks the original 472,803 transient time rows across 100 traces, including the clocks and the current integration.

```sh
python3 -B characterization/monitor/recount.py
python3 -B -m unittest -v characterization.monitor.test_recount characterization.monitor.test_decisions characterization.monitor.test_independent characterization.monitor.test_readout
python3 -B -m characterization.monitor.decks --forecast-only
python3 -B -m characterization.monitor.verify
python3 -B -m characterization.monitor.analysis
# Fetch each pinned raw evidence commit and replay the saved time series
python3 -B -m characterization.monitor.verify --raw --fetch
```

The [index](records/index.json) binds each batch to a public workflow and archive. [The replay workflow](../../.github/workflows/waveform-replay.yml) splits `private-monitor` across the two layouts. See also the [digital pin simulation](../../asic/controlpreload/) and the [bench witness](../../bench/witness/). These exercise related commands in different evidence classes.
