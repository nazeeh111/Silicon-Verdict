# A registered choice that failed to transfer

[Interactive comparison](https://nazeeh111.github.io/Silicon-Verdict/decisions/) · [Design](../../asic/toggle.md) · [Forecast](transfer.md) · [Scored table](contrasts.csv) · [Operator protocol](../../bench/toggle.md)

The development layout produced four specific tests. **None of the four retained both the predicted direction and the required control margin under the second mapping.** One comparison reversed across both copies in all three corners. A second gave conflicting signs between copies. Two more no longer had a common path certificate. These are model results. There are no new device samples, timing observations or energy measurements.

## Timeline

1. The [plan](https://github.com/nazeeh111/Silicon-Verdict/commit/78cd2a84dcb9a735875563723baca985e773a512) fixed the two mapping choices and search. Both used precisely the same RTL, pinout, 1×2 outline, IHP library revision, clock and checker.
2. The [AREA 0 implementation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48963223135) received the [development analysis](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48965426082). Every initial pair of bytes was considered with the low bit of A inverted. All four copies had to agree on an actual target bit change with one stable-side path per lane. Each quadruple of directed paths contributed its smallest input word to conditional timing analysis. We computed 2,040 distinct path queries across 224 representative trials. There were no unresolved queries. Choosing the best of many trials makes these development margins optimistic.
3. The [public lock](https://github.com/nazeeh111/Silicon-Verdict/commit/d86444cb305e6c91377eec662081f9557ed5c452) includes the selected trials, predictions and the SHA-256 of all six complete result files. Each restored file matched the lock. The original [development evidence](https://github.com/nazeeh111/Silicon-Verdict/tree/3f5f9bba7731485b9e6309317e8cbeddb5156dec) includes unmodified timing reports.
4. The [DELAY 4 implementation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48967864406) was launched from that lock. [Its evaluation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48977624185) never selected another vector, bit or direction. Two trials qualified for 24 exact queries, the other two had no joint witness. [Raw reports](https://github.com/nazeeh111/Silicon-Verdict/tree/f11d7157a82fa4e5cef3063fb3c07d9f3d457c1f) and [both manifests](builds.json) allow reconstruction.
5. A [separate repeat of AREA 0](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48967875628) checks reproducibility of the development macro. A maintainer repeat is distinct from the held-out mapping and an independent laboratory replication.

## What changed?

The signed pair margin is the smallest lead of the predicted loser minus the predicted winner over the six copy-corner combinations. Control clearance is the smallest lead of either circuit above that corner's slowest reference. Both must be strictly greater than 50 ps under the predeclared ±25 ps sensitivity setting. All numbers in the body of the table are picoseconds.

| Frozen trial | AREA 0 pair | AREA 0 control | DELAY 4 pair | DELAY 4 control | Transfer |
|---|---:|---:|---:|---:|---|
| Add vs Skew | 126.420 | 262.910 | −65.950 | −1,968.336 | Copies disagree |
| Add vs Select | 228.325 | 546.086 | −1,194.076 | −92.772 | Order reversed, control veto |
| FIR vs Select | 275.797 | 282.600 | — | — | Missing joint witness |
| FIR vs Split | 190.799 | 630.526 | — | — | Missing joint witness |

The modeled Direct-versus-Select outcome reversed for addition in **all six** copy-corner comparisons. At the typical corner, Select needed 346.940 and 337.563 ps less lead on AREA 0. It needed 253.553 and 782.324 ps more on DELAY 4. A control also became limiting. No physical reversal can be inferred. For Direct versus Skew the two copies disagree at every corner. Calling either zero or two of these outcomes a physical reversal would be unwarranted.

The nominal static reference ceiling changed from 1.208465 to 3.056221 ns. Non-fill cell count changed from 3,274 to 4,093 and reported wire length from 85,310 to 154,225 µm. The synthesis strategy, topology, placement, routing, and clock implementation are coupled. These data cannot assign the difference to any single cause. The more conservative, independently scored SDF envelopes already rejected **all four** development trials at ±25 ps. A selection policy requiring both models would have abstained on the entire frame. It cannot claim a lower error rate at zero coverage.

## Reproduce

From the repository root, `python3 -m characterization.toggle.audit` rechecks the forecasts and scores from the committed record. Add `--fetch` to restore all issued, pin-by-pin timing reports by immutable Git commit, reparse the exact directional chains and verify their SHA-256 values. The original GDS and gate proof are linked by the implementation record. Repeating the digital analysis uses the [pinned instrumented OpenSTA workflow](../../.github/workflows/stimulus.yml). With the stated toolchain and dependencies installed, use

```sh
python3 characterization/library.py --fetch
python3 characterization/exercise/instrument.py
python3 -m characterization.toggle.run area --fetch --sta build/timing-tools/bin/sta --check
python3 -m characterization.toggle.run delay --fetch --sta build/timing-tools/bin/sta --check
python3 -m characterization.toggle.export --check
```

The **lead** is the time of the clock crossing minus the UI0 crossing at the specified macro planes. Delays to be observed at board pins include a different cross-channel skew. The post-route test asks for a conditional data path, subtracting the fixed 4 ns external timing allowance. No conversion to a period or frequency is valid. Off-path logic is assumed stable inside the timing model. Nonzero interconnect delay, hazards and environmental variation remain physical questions. The negative transfer result does not disprove a specific device prediction, nor does it invalidate a repeat of the identical mapping.

## Why the filter cases are unresolved

The [post-lock diagnostic](diagnosis.json) walks backward from each actual capture D pin, independently of the forward mask intersection. In DELAY 4 it reaches a gate with several changing inputs in lanes 8, 9 and 12 on the Select trial, and in lane 10 on the Split trial. The stability criterion fails there. All sixteen AREA 0 endpoints have a single switching path.

The controller schedule also exercised **all four** frozen vectors on both complete gate netlists, even the cases without a joint path certificate. All 864 functional reads agreed with the independent integer oracle under early and late edge orderings. This is a zero-delay functional check. It confirms that loss of a path certificate can coexist with correct settled arithmetic. To reproduce, install the pinned toolchain and IHP libraries, then run `python3 -m characterization.toggle.diagnose --fetch`.
