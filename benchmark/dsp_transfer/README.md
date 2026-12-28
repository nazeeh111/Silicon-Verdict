# When a shared pre-add helps a signed filter

Adding the assistant's Share design improved the choice on three of eight reference filters and hurt on one. Mean regret fell from **9.4243% to 5.7500%**. That result depends on one filter. Omitting `t06` turns the 3.6743 percentage point gain into a **1.2430 point loss**. On all 16 filters together the expanded menu picked the winner more often but had slightly higher mean regret.

[Public prediction freeze](https://github.com/nazeeh111/Silicon-Verdict/tree/a4a86216a1241b2ecef67a5d70acabb75e8ffb38/benchmark/dsp_transfer) · [Plan](PLAN.md) · [Choices](picks.csv) · [Four-input maps](four.csv) · [Six-input maps](six.csv) · [Filter scores](scores.csv) · [All pairs](pairs.csv)

## What was tested

A three-tap filter computes a fixed weighted sum of three signed four-bit samples. Infer leaves the multiplications to synthesis. Digits expands the coefficients into shifted additions and subtractions. Share first adds or subtracts selected samples so they can use the same weight. The assistant wrote the Share proposal and implemented both standard controls. This compares three RTL constructions. It cannot isolate an effect of AI authorship or establish a new algorithm.

The [generator and scorer](contest.py), inputs, designs, four-input maps and choices were fixed before any six-input result. A lookup table (LUT) implements a Boolean function of up to the given number of inputs. Cost is the number of LUTs times the longest chain of LUTs. Use the smallest four-input cost to choose a design. Then measure how far its six-input cost exceeds the lowest six-input cost among all three, as a percentage of that minimum. The same denominator applies to both menus.

These are Yosys and ABC mapping results. The two stages share a synthesis toolchain. Neither includes placement, routing, dedicated DSP blocks, physical timing or chip measurements. Fabrication remains on **HOLD**.

## Both forecasts and their limits

The first [forecast](PLAN.md) held on the reference set. The conventional selector picked Digits every time. The expanded selector added Share to the menu. A hit means choosing a minimum-cost design after six-input mapping.

| Filter group | Conventional regret | Expanded regret | Hits before → after | Gain in percentage points |
| --- | ---: | ---: | ---: | ---: |
| Eight reference filters | 9.4243% | 5.7500% | 4 → 6 | +3.6743 |
| Eight in the challenge pool | 0.8270% | 4.6301% | 6 → 6 | −3.8031 |
| All 16 | 5.1256% | 5.1901% | 10 → 12 | −0.0644 |

The second and third rows are descriptive. Dropping one reference filter at a time produced gains from −1.2430 to +8.7706 points. The additional count-first and depth-first selectors had reference regrets of 7.0482% and 10.5119%. Share beat the better conventional design on six of the 16 tasks and lost on ten.

The second forecast also held. In the separate challenge pool, select pairs where one four-input map used fewer tables but more levels. Of those pairs, **3/13** reversed their cost ordering at six inputs, compared with **2/24** unselected reference pairs. None of the remaining 11 pool pairs reversed. There were no product ties. Two of the three targeted reversals involve the same Share design on `t12`. The pairs share candidates, and the targeted rate cannot estimate prevalence.

## Every changed choice

Each switch went from Digits to Share. The numbers below are six-input costs. Positive gain means less regret.

| Filter | Coefficients | Digits | Share | Gain in percentage points |
| --- | --- | ---: | ---: | ---: |
| t01 | 13, −15, 17 | 225 | 190 | +18.4211 |
| t02 | 9, 13, −15 | 215 | 205 | +4.8780 |
| t05 | 13, −15, 27 | 250 | 330 | −32.0000 |
| t06 | 17, 21, −31 | 290 | 210 | +38.0952 |
| t10 | 11, 23, −27 | 320 | 306 | +4.5752 |
| t12 | 9, 13, 29 | 240 | 324 | −35.0000 |

On `t06`, Share factors the sum as `17(x0 + x1) + 4x1 − 31x2`. Both six-input maps have five levels. Share uses 42 tables against 58 for Digits. On `t12`, Share won at four inputs with 61 tables and nine levels against 76 tables and eight levels. At six inputs Share lost on both dimensions, with 54 tables and six levels against 48 tables and five levels.

## Reproduce

From the repository root, the first two commands use only the Python standard library. The [independent tests](test_contest.py) rebuild the rankings from the recorded counts and levels, check both forecast results and verify the pre-add identity on all 65,536 filter and input combinations. These checks cannot by themselves authenticate a map.

```sh
python3 -B benchmark/dsp_transfer/contest.py check
python3 -B benchmark/dsp_transfer/test_contest.py
```

For full regeneration use Python 3.11 or later and the [recorded Yosys and ABC versions](PLAN.md). The second command needs the freeze commit in the local checkout. Existing records must match exactly. Different tool builds may change the mapped networks or their numbering.

```sh
python3 -B benchmark/dsp_transfer/contest.py predict
python3 -B benchmark/dsp_transfer/contest.py evaluate --freeze a4a86216a1241b2ecef67a5d70acabb75e8ffb38
```

All 48 source proofs passed Yosys SAT and a separate one-unit mutation failed as required. Each of the 96 exported networks agreed with independent integer arithmetic on all 4,096 input words. No entry failed qualification or was dropped.
