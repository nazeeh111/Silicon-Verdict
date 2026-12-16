# Does predicting a stored bit help choose a test pulse?

The [second timing executable](../outline/response/history/builds.md) admits four of six original fixed periods. Its fast Stored interval is empty at a 25 ps allowance. The six earlier reduced-circuit successes are a separate result.

**Scaled predicted 16 of 18 four-bit readings. Common predicted 12.** They differed in four forecasts, all correct under Scaled. The Scaled rule then chose a successful pulse in only four of six cases. In the earlier experiment the guarded midpoint worked in all six. Every new spacing fails at least one digital guard. No project silicon is involved.

[Interactive timing explorer](https://nazeeh111.github.io/Silicon-Verdict/headroom/) · [Download all 144 lane readings](../../../docs/headroom/readings.csv) · [Registered proposal](https://github.com/nazeeh111/Silicon-Verdict/commit/c8767f62447f52b17350ba6b98e2e4ba6bef1ebf) · [Exact inputs and forecasts](frozen.json) · [Assigned jobs](runs.json) · [Evidence index](records/index.json) · [All outcomes](results.json) · [Clean reconstruction](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49487731722)

## Why this decision is difficult

An earlier simulated input arrived before the local clock, yet the register kept its old bit. We used the [split on the prior panel](../spacing/) to set one allowance of 95.3865 ps. For each replica add its prior signed time relative to the second local clock to the original midpoint. This gives an estimated arrival relative to a fixed reference. Add 50, 100 or 175 ps to the later of the two projected Prefix inputs to choose three new spacings. For each lane, predict a new bit when the projected arrival plus the allowance is at or before that spacing. Common uses the same allowance for all corners. Scaled adjusts it using the relative period implied by the high and low pulse-width checks, about 60.185 ps for fast (FF), 95.3865 for typical (TT) and 154.435 ps for slow (SS). Neither method saw these new waveforms. They use the same previously studied inputs and layout.

The reduced 122-register circuit reads bit 7 after changing B in an eight-bit subtraction. Active holds A at 0 and changes B from 0 to 2. Stored holds A at 128 and changes B from 0 to 4. Lane order is 2 and 7 for Direct, 3 and 6 for Prefix. The target is old on Direct and new on Prefix.

## Predictions

| Method | Exact / 18 | FF | TT | SS | Bits / 72 | Predicted new incorrectly | Predicted old incorrectly |
|---|---:|---:|---:|---:|---:|---:|---:|
| Scaled | 16 | 6 | 5 | 5 | 67 | 1 | 0 |
| Common | 12 | 5 | 5 | 2 | 62 | 5 | 1 |
| No allowance | 8 | 4 | 3 | 1 | 56 | 12 | 0 |
| Always target | 8 | 4 | 3 | 1 | 56 | 12 | 0 |
| Always old | 3 | 0 | 1 | 2 | 46 | 22 | 0 |
| Always new | 0 | 0 | 0 | 0 | 22 | 0 | 46 |

Each entry is one intended decision under two solver settings. The 36 new runs share 12 earlier initialization controls. For one trial the calculated bits differed by numerical setting. No rule earns any of its four bits. They are separate from incorrect old or new calls. Six other trials had disagreement between circuit replicas, stable across both numerical settings. The observed changes across adjacent qualified spacings did not include a new-to-old transition. No continuous failure boundary follows.

| Input | View | Target | +50 ps | +100 ps | +175 ps |
|---|---|---|---|---|---|
| Active | FF | 0011 | 0001 | 0011 | 0011 |
| Active | TT | 0011 | 0001 | 0001 | 0011 |
| Active | SS | 0011 | 0001 | 0001 | Unqualified |
| Stored | FF | 1100 | 1101 | 1100 | 1100 |
| Stored | TT | 1100 | 1111 | 1100 | 1100 |
| Stored | SS | 1100 | 1111 | 1111 | 1100 |

The two allowance rules were both correct on twelve trials. They both missed Active TT at +100 ps. Scaled alone got Active SS at +100 ps, Stored FF at +50 ps and Stored SS at +50 and +100 ps. The Active SS reading at 2813.4095 ps is unqualified. It was 0001 at 8 ps steps with relative tolerance 1e-4 and 0011 at 4 ps with tolerance 2e-5. We retain the [two](records/ss/h175/executed.json) [observations](records/ss/h175-fine/executed.json). A [separate experiment](refine/) changed step and tolerance independently. Only the step changed a bit. A retrospective timing allowance fits the interpolated leads by less than 0.079 ps. The adjacent saved samples leave no robust allowance. The original reading stays unqualified.

Replacing forecasts of arrival with the new observed crossings preserves all three allowance methods’ vector counts. The full 72-bit mean and maximum extrapolation errors are withheld. For the 68 qualified bits alone, a secondary calculation gives 3.936 ps mean absolute error and a maximum of 28.424 ps. All trials belong to one selected comparison, with no independent-device interpretation.

## Choosing a pulse

Each rule takes the shortest spacing for which it predicts the target. No rule abstained. Scaled succeeded on 4/6, Common on 3/6, Zero on 0/6. Always selecting +50, +100 or +175 ps succeeded on 0, 3 and 5 of six. Only the original midpoint completed every case. It was on average 173.047 ps above the shortest tested success including the midpoint. Comparisons of mean excess over fewer than all six are withheld. **Keep the guarded reference**. Neither the stress tests nor a predicted four-bit vector qualifies a physical clock.

## Reproduce

~~~sh
python3 -m unittest bench.lineage.headroom.test_protocol -v
python3 -m bench.lineage.headroom.assess
python3 -m bench.lineage.headroom.export
node test/headroom.cjs
python3 -m bench.lineage.headroom.assess --fetch
python3 -m bench.lineage.headroom.assess --raw
~~~

The fourth check matches each displayed reading with its individual source. The last two verify full voltage archives, with and without retrieval. The registered decision record has SHA-256 `7e51226a83133e01567942198d8826058566867eb608a870d012136f523e6084`. Missing jobs block scoring. The pure arithmetic in score.py has no authority to issue evidence. The empirical evaluator checks the run, deck, model, raw waveforms or retained strict diagnostics, prior controls and plan.
