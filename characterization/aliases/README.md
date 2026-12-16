# The predicted bit and the stored byte

At **1,532 ps** the predicted pattern on bit 3 occurred in all 48 lane observations. Only 15 complete bytes were right. The same routed Signed lane passed on two inputs and failed on the third. Its neighboring copy passed on just one. The sixteen selected conditional paths were identical across inputs.

These are ngspice simulations of two [one-tile designs](../../asic/fourway/), with ideal supply and direct input drive at typical, 1.20 V and 25 °C. The six layout and stimulus combinations share a design, device models, path descriptions and an experiment selected using earlier results. A binomial interval treating 48 lanes as independent devices would misrepresent the experiment.

[Prediction and exclusion rules](plan.md) · [Pre-run lock](https://github.com/nazeeh111/Silicon-Verdict/commit/a1d5281d272eb2c2333ef185f251980d56dc9aa1) · [192-row CSV](records/readback.csv) · [Integrated results](records/findings.json) · [Archive inventory](records/index.json)

## Check a forecast

Apply `Q ← (21A + 25Q) mod 256` twice with all four programs enabled. The selected probe expects both Signed and both Binary copies to capture bit 3 correctly, with the opposite outcome for Direct and Skew. Each program has two copies per layout. This is a directional prediction, so a predictable wrong bit counts toward the 48 agreements. **24 of 48 bits** equal the mathematical answer.

| A | Preload → launch → target | Target bit 3 | Bit agreements | Bytes correct | Correct Signed lanes, original | Correct Signed lanes, exchanged |
|---:|:---|---:|---:|---:|:---|:---|
| 61 | 0 → 1 → 26 | 1 | 16/16 | 6/16 | 7 and 8 | neither |
| 205 | 2 → 3 → 28 | 1 | 16/16 | 5/16 | 7 | neither |
| 77 | 114 → 115 → 140 | 1 | 16/16 | 4/16 | neither | neither |

All twelve Binary words pass this test. The remaining three passes come from Signed. For A = 205 the original lanes 6 through 13 store `68 28 24 64 28 84 52 28`. The adjacent Signed copies store 28 and 24. Both have bit 3 set. A single-bit read loses the failure on bit 2. Agreement on the chosen conditional paths does not imply the same timing for other bits of a byte.

## Every tested separation

| Rising-edge spacing | Layout and input pairs admitted | Correct bit 3 | Correct bytes | Unresolved bytes within admitted pairs |
|---:|---:|---:|---:|---:|
| 1,250 ps | 4/6 | 11/32 | 8/32 | 0 |
| 1,532 ps | 6/6 | 24/48 | 15/48 | 0 |
| 1,782 ps | 6/6 | 48/48 | 26/46 | 2 |
| 5,000 ps | 6/6 | 48/48 | 48/48 | 0 |

The 1,250 ps observations on the original layout with A = 205 and 77 failed control bit 24 in both numerical settings. Their 16 arithmetic outputs are visible and excluded. At 1,782 ps the two settings disagree on state bit 54 in the original A = 77 case and bit 109 in the exchanged A = 205 case. These are byte bits 6 and 5 respectively. Bit 3 remains readable in both. Blank verdicts in the CSV mean withheld. The flag `qualified` indicates valid controls, not that a byte has a binary value. Coarse brackets, reversals, left censoring and unresolved outcomes remain separate in the JSON.

## A clocked idle subtraction

The auxiliary simulation keeps A = 61, preload 0 and 5,000 ps spacing. Integrate the modeled rail from 250 ps before launch through 3,000 ps after capture. Subtract the mask-zero run at the same numerical setting. Both stored copies of the enabled program and every other state must match the oracle. These values are for the **whole bank over the 8.25 ns window**. The idle row is absolute. All other rows are differences in pJ. The machine record gives both absolute values, paired differences and extreme cross-setting differences in aJ.

| Mask | Original 8 ps | Original 4 ps | Exchanged 8 ps | Exchanged 4 ps |
|:---|---:|---:|---:|---:|
| Idle, absolute | 24.425434 | 24.407766 | 24.421817 | 24.407476 |
| Direct | 4.127919 | 4.124969 | 3.713985 | 3.712757 |
| Signed | 3.774669 | 3.773204 | 4.191621 | 4.190949 |
| Binary | 2.890014 | 2.889938 | 2.384883 | 2.384561 |
| Skew | 3.944422 | 3.942992 | 4.333892 | 4.333453 |
| All four | 14.731612 | 14.725847 | 14.624363 | 14.621881 |

The mask changes switching across a shared network. Clock and active monitors remain present. Pad, input driver and external readout energy are absent. The apparent Direct versus Signed difference changes sign after exchange. This one input cannot identify energy per operation, a design winner, measurement precision or a hardware supply budget.

## Reproduce

Use a full clone with the main history. The compact checks below need the committed files. Add `--fetch` to the first command for all 68 raw simulations from the pinned public evidence branches, or `--raw` with a populated local archive. Rebuilding each input uses the original routed records. To check just one pair of settings use `--point four original b --fetch`.

```sh
python3 -B -m characterization.aliases.verify
python3 -B -m characterization.aliases.analysis
python3 -B -m unittest characterization.aliases.test_readout characterization.aliases.test_analysis
```

The [workflow](../../.github/workflows/waveform-replay.yml) option `aliases` independently restores each layout and compares the entire reconstructed panel with the locked index. The [readout](readout.py) checks 125 clocks and all 124 stored bits, using three late times, both neighbors and the interpolant. The [second reader](verify.py) checks the printed voltages, pulse order and all archive bindings. The [frozen protocol](plan.md) gives the sampling and veto rules. No action here programs hardware or submits a design.
