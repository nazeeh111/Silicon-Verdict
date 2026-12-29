# Can the control pass at the comparison clock?

This is a retrospective extension of the [paired schedule](plan.md). It uses previously released unfilled layouts. We have seen the control summaries, the original optima and the eight-bit Direct-first typical bypass peaks. Some of those peaks exceed the example request. This record fixes the comparison before solving the joint problem. It makes no new prospective layout or device forecast.

## The additional condition

Use the same two orders, directions, encoded mode, whole input distribution and objective as the primary calculation. Keep the 25 ps static timing allowance and 25 ps pulse error. A separate bypass transaction must pass at the **same nominal request** in that layout, even if the delivered pulses differ within the allowances. Require the pass at both nominated bits. Also report the alternative requiring all 64 bypass data paths to meet setup. Meeting setup does not imply that all bits have observable retention. Use the archived maximum over nonlaunch paths and launch echoes as another required lower bound in every control calculation.

The bypass trial keeps both stored words, start carry, register enables and chosen bypass polarities. Set control bits 2 and 3 high in that trial to match the archived case analysis, and set bit 7 high. The source selects the replicated bypass value independently of decoding. A target must start with the stored value and change to the same intended bit as arithmetic. Check this against integer addition and the command reader. Do not imply the original arithmetic and bypass stimuli always have those two decoder bits high.

## Comparison

1. Verify source identities, both transition signs, path endpoints, tap directions and controls for each of 18 layout and corner combinations. Reconcile the per-bit reports with the published peaks. Check controls at the original settings as well as after optimization.
2. For each width and corner solve the unchanged arithmetic problem, add control paths alone, add the two selected bypass endpoints per layout, then use all bypass endpoints. Report mass on the original denominator of 2^65, a shared request and separate requests. Reoptimize with a floor of one on all four targets. Report the first optimum on ties. Check both integer inequalities directly, including the open upper end. Cross-check the weighted optimizer with a second implementation.
3. Under the shared budget, report the original first and most tolerant optimum. Count all settings that preserve the original best mass after each added requirement. If multiple sets of inputs tie, evaluate each on its own hits. Show per-layout target, tap and whole-lane margins for the zero-input, rising-carry, eight-bit typical example.
4. Taps are observations. Requiring all of them to settle would change the test. Describe predicted prefix lengths, ambiguity and saturation on selected inputs under the same threshold assumptions. Retain uncertain readings as such. Check the additional all-taps condition separately. A real tap near a boundary could violate this model.

This tests the stronger requirement of clean controls at a common nominal interval. Failure to meet the requirement leaves open a separate reference clock, a different measurement protocol or a new design. A passing model does not qualify actual pulse transfer, metastability, input stability, integrated timing, waveform shape or equipment. The 125 ns design check is independent. No board access, expense or submission. **HOLD** for physical use.

## Fixed inputs

Use [the released arithmetic schedule and tie census](https://github.com/nazeeh111/Silicon-Verdict/tree/690075a2f9d798cc05442f52572ef3b6ea830d46/bench/carrytile/orders) and the timing reports from that revision. SHA-256 digests are listed below.

```text
6312f8f7be9be602d0f57a1b76771c3ccefb7913f987fa5575523537b17322a0  asic/carrytile/encoded/layout/analysis/views.json
70d09901c9941540918e6563f9d450ce3c71d87dfa1cffe7f687cab3535342d3  asic/carrytile/encoded/layout/analysis/replies.zip
75758a16194588aba19196de3f92cc081cbce8c187d609f43ef9aa3c0cca2525  bench/carrytile/orders/results.json
17b96d9731c79f657410295fcefcc277763f8e4cb2194f2af07fcb04da84812e  bench/carrytile/orders/ties.json
```
