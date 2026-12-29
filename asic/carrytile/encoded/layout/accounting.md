# Which parts of the reported path account for the gap?

The [six placements](decisions.md) change the mean winner when the lanes exchange positions. This analysis uses the existing reports to ask a narrower question. How large is the contribution of the cell arcs labeled for hold repair?

**Three of six mean signs are sensitive to this one term at every corner.** At typical on Direct-first width eight, the signed gap is +273.339 ps. The delay cells alone contribute +368.441 ps. The remaining terms sum to −95.102 ps on the same endpoints. Allowing each lane to pick its slowest bit again brings the result to −6.431 ps. This is an arithmetic decomposition of timing reports. A modified netlist would require new routing, loads and timing checks.

## Scope and attribution

We trace the [registered source](projects.json) to a physical lane and its 32 result registers. The generator recreates both source programs, checks the complete RTL and verifies the lane instance, port and enable. A structural traversal checks all 384 register D pins against the corresponding operand columns, private state, enables, complement and bypass controls. It stops at the two launch gates. The [result](analysis/accounting.json) includes method source hashes, register-pin hashes and structural fingerprints with instance names. The [earlier negative control](../../bypass/lane_binding/) showed why correct sums and bypass tests alone cannot establish which source was assigned to a lane. Synthesis may rewrite both programs.

Direct uses inferred addition. Neural comes from the [small prefix predictor](../../../../benchmark/trace/), with 2,410 trained network parameters. The label refers to a source proposal. It does not establish that the emitted logic preserved a named prefix architecture.

The [raw timing archive](analysis/replies.zip) contains primary and complemented reports. For every one of 9,216 signed rows we check the pin-and-transition fingerprint, source and destination, printed times and gate-model terminals after the shared arithmetic gate. The [OpenROAD resizer guide](https://openroad.readthedocs.io/en/latest/main/openroad/rsz/README.html) identifies the `hold` instance prefix. In these paths after the gate, it coincides exactly with the `sg13cmos5l_dlygate4sd3_1` cell. No such path contains more than one. The shared delay line upstream is outside this count.

## Period accounting

Read times in seconds and round printed arrivals individually to integer femtoseconds. For one directed path, start at the arrival on the shared arithmetic gate output. Add each successive arrival difference, separating the delay-cell arcs, other cell arcs and net increments. Add the reported setup margin and 250 ps uncertainty. Subtract the capture clock arrival and the clock reconvergence pessimism correction. Keep the residual needed to match the original 125 ns minus reported slack. Its absolute size never exceeded **25 fs** (0.025 ps). The common prefix and uncertainty cancel on each class comparison. A cell arc includes the effects of load and slew. The net increment alone cannot quantify the full effect of wiring.

The table uses uniform inputs at typical. All gaps are Direct minus Neural and refer to required period, so a negative sign favors Direct. Fixed subtracts the delay-cell term at the original targets. Reselected subtracts each candidate's own term before picking the largest remaining compatible endpoint. Switched is input mass for a strict sign reversal after reselection. Moved is input mass for which at least one chosen endpoint changes.

| First lane | Bits | Original (ps) | Delay cells (ps) | Fixed (ps) | Reselected (ps) | Switched | Moved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 0 | −15.597 | +1.065 | −16.662 | −16.465 | 0.320% | 0.181% |
| Direct | 8 | +273.339 | +368.441 | −95.102 | −6.431 | 65.626% | 40.628% |
| Direct | 32 | −103.007 | −4.092 | −98.915 | −101.092 | 9.375% | 40.625% |
| Neural | 0 | +114.971 | +175.829 | −60.858 | −25.807 | 18.853% | 18.796% |
| Neural | 8 | −145.534 | −342.399 | +196.865 | +121.221 | 81.271% | 41.619% |
| Neural | 32 | +249.374 | −36.462 | +285.836 | +368.238 | 9.428% | 47.661% |

Both versions of the calculation change the mean sign on the same three layouts at fast, typical and slow. Small adjusted values remain small. For example, −6.431 ps does not cross the 50 ps reporting margin. Discounting an arc changes neither the original scores nor the hold requirement.

## Reproduce

The [compressed table](analysis/terms.csv.z) contains one CSV stream using zlib. The `complement` column is a mask on the timing query. Zero is the original view and 12 enables both complements. The first command checks the per-class arithmetic by forming two integer sums and reconstructs the complete table of means. It includes deliberate source, control, pin, connection, time and cell substitutions. The second command reparses the full reports and compares each output.

```sh
python3 -B -m unittest -v asic.carrytile.encoded.layout.test_account
python3 -B -m asic.carrytile.encoded.layout.account
```

These checks are retrospective, with zero hardware measurements. The layouts and operating decision remain on **HOLD**.
