# Can we still test the exact cases we promised?

[Offline Python kit](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-reserve.pyz) · [Standalone proof checker](certificate.py) · [Named inputs](fourteen.txt) · [Four certificates](named.json) · [Compare flexible schedules](README.md)

A replication protocol already names the inputs. Replacing a lost comparison with one of equal weight could answer a different question. This tool checks the original case IDs against the verified timing windows. It either finds the **fewest settings** that protect every required group or identifies a group whose entire window could be rejected. With a fixed budget it instead calculates the **widest single band** that can be rejected anywhere.

The model assumes one rejection affecting all uses of every programmed period in a closed interval. It allows no replacements or extra observations after rejection. The calculations use setup models and simulated observability checks. They contain no device observations and authorize no hardware.

## Start in an empty directory

Use Python 3.12 or later. The [57,775-byte app](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-reserve.pyz) contains everything needed for the example. It uses the standard library. No packages, server or network are needed. Its SHA-256 is `9d5e3c5789672a758800e66c04b8506adca1f87272f2b68053d186912790b03f`.

~~~sh
python3 -IB silicon-verdict-reserve.pyz
python3 -IB silicon-verdict-reserve.pyz demo --export example
python3 -IB silicon-verdict-reserve.pyz protect example/original --case-list example/fourteen.txt --budget 25 --out bound.json
python3 -IB silicon-verdict-reserve.pyz verify example/original bound.json --case-list example/fourteen.txt --budget 25
~~~

The first command checks four examples without writing files. The export creates a new directory with the source report, names and a portable viewer. The proof for 25 settings must report 40,999 femtoseconds. At 41,000 femtoseconds the very same cases require at least 26 settings.

**Independent verification.** A recipient can use the [standalone verifier](certificate.py) alone. Give them the original four-file clock report, the agreed budget, the input list and the certificate. The recipient should recover the budget, labels and any required presets from the frozen protocol. Blindly copying them from the proof would leave a substitution undetected.

~~~sh
python3 -IB certificate.py example/original bound.json --case-list example/fourteen.txt --budget 25
~~~

This checker imports no project code. It validates the report digests, target list, cost, request grid, retained settings, all chosen observations, lower bound and first failing width. Use the [upstream verifier](../) on the source lane CSV or timing reports to check the original model, too. Neither a digest nor a self-consistent input file authenticates a measurement or a registration time.

## Which inputs matter?

The example uses three different commitments from the same 268-case adder report, with 239 blocked and 29 eligible. The denominator for the original arithmetic model counts all ordered 32-bit operand pairs and both carry values.

| Required cases | Question | Checked answer |
|---|---|---|
| Original two five-bit cases | Lose any one preset | Four settings are necessary and sufficient |
| Same two cases | Lose any 3 ps band | Impossible at every budget |
| All 29 eligible cases | Lose any one preset | 38 settings are necessary and sufficient |
| All 29 eligible cases | Lose any 50 ps band | Impossible, with 15 windows erased in at least one scenario each |
| Fourteen explicitly named cases | Lose any 50 ps band | 26 settings are necessary and sufficient |

The two five-bit cases each have an accepted window from 44,814 to 44,817 ps in the Direct-first layout. A 3 ps closed band can erase it, including both endpoints. Collecting more observations inside the same window cannot change that result.

The [14-case list](fourteen.txt) was selected **after** inspecting all 29 eligible cases. It contains exactly those for which every required window spans more than 50 ps. These are 14 cases of a known model, with a combined uniform-input weight of 33,719,433 / 8,589,934,592. This is a sensitivity example. It cannot replace a prior commitment to all 29. The named list stays fixed through this entire budget comparison.

| Budget | Widest protected band on the 1 fs scale | What happens one fs later |
|---:|---:|---|
| 23 | No guarantee at zero width | Losing one setting already requires 24 |
| 24 | 30.999 ps | 31 ps requires 25 |
| 25 | 40.999 ps | 41 ps requires 26 |
| 26 | 59.999 ps | 60 ps erases a required window completely |

The limiting case at 60 ps is `c1-k23-q00800000` in the Direct-first layout. Its window is 49,904 through 49,964 ps. The 1 fs scale describes a mathematical rejection width. The programming grid in this example is 1 ps. The calculation does not imply that the hardware or a clock reader resolves a femtosecond.

To reproduce a fixed-width question or inspect the two flexible objectives, use

~~~sh
python3 -IB silicon-verdict-reserve.pyz protect example/original --eligible --band-ps 0 --out all.json
python3 -IB silicon-verdict-reserve.pyz protect example/original --original --band-ps 3 --out blocked.json
python3 -IB silicon-verdict-reserve.pyz protect example/original --case-list example/fourteen.txt --band-ps 50 --out named.json
python3 -IB silicon-verdict-reserve.pyz compare example/original --budget 4 --band-ps 50 --out alternatives.json
~~~

Open `example/explore.html` and select `alternatives.json` for the flexible plans. The viewer accepts `compare` files. The separate `protect` proofs go to `verify`. A verified impossibility is a valid certificate. Software should check `possible` for a fixed width or `last_fs` for a budget before considering a test schedule.

### Use an unfamiliar circuit

Make and verify an original report with the [clock planner](../) and your timing data. Replace `example/original` in the commands. Keep inputs and results private. Each plan folder must contain just `cases.csv`, `pins.csv`, `plan.json` and `index.html`.

- Use `--original` to preserve exactly the cases the old schedule covered. Use `--eligible` for all cases with usable upstream windows. These options can request different populations.
- Use `--case KEY` repeatedly or `--case-list names.txt` for one ID per line. Empty lists, unknown cases, duplicates and cases already blocked at the upstream stage are errors. No credit is transferred between cases.
- The original clock menu and error allowances stay fixed. Required periods remain in the budget and can be lost. Add `--release` on both commands only when the protocol allows dropping those commitments. Other periods may move.
- Each selected case and clock group receives two observations separated by more than the band width. Each observation includes all linked runs. Collect them before the loss. No one observation can protect a group from its own rejection. A logical assignment can involve several acquisitions. The minimum concerns the number of calibrated periods.
- Large problems can require many branches. The solver stops without a certificate at the state limit. The default is 200,000 search nodes per width. A deliberate `--limit 0` removes the node limit. No partial bound is described as an optimum.

## Why a second lab can check the answer

Let [a,b] be a group's closed window on the programmed menu, and let B be the rejection width. The whole group survives every rejection exactly when its earliest and latest selected requests differ by **more than B**. If the window span is at most B, its two endpoints supply an impossibility witness. Otherwise choosing every window's endpoints gives a finite upper bound. Larger windows containing a smaller required one can be omitted during the search.

**A lower bound.** Use integer femtoseconds. Every valid solution needs two distinct requests in [a,b], one in [a,b−B−1] and one in [a+B+1,b]. Some observations can serve multiple requirements. This relaxation only asks for counts in ordinary intervals. It can be solved exactly by processing intervals in increasing order of their right endpoints. Include retained settings first. When short, choose the rightmost unused legal settings in the current interval.

To see optimality, take a minimum feasible completion that includes all settings chosen so far. It must contribute at least the missing count in the current interval. Exchange those extra settings for the rightmost available ones. Each moved point goes weakly right and remains inside the current interval. Earlier intervals are already satisfied by the retained and chosen settings. A later interval containing the old point begins no later than it and ends no earlier than the current right endpoint. It therefore contains the replacement. Induction proves the count is minimal. The verifier works in the reverse direction with earliest legal settings. This argument applies to menus with gaps.

**When a lower bound is too optimistic.** A relaxed schedule can have two hits that are too close. Choose a closed band that deletes all hits for one such group. Every protected schedule needs a hit to the left or a hit to the right, possibly both. The proof tree records the group and band start, then covers those two branches. Each adds a count requirement on one side and excludes the current schedule. The menu is finite. A leaf needs only the greedy count to rule out all smaller budgets. A null tree means the root bound already suffices. The verifier rechecks both branches and independently checks the supplied pair for every required group, including the windows omitted during search.

**The inverse question.** Every schedule valid for a width is valid for smaller widths. Binary search locates the last compatible integer width. The certificate contains both a successful schedule at that width and a minimum-cost or impossibility proof one femtosecond later. If no setting loss can be tolerated, only the zero-width failure proof is needed.

## Build and test

From the repository root run

~~~sh
python3 -B -m clockplan.reserve.named
python3 -B -m unittest -v clockplan.reserve.test_cohort
python3 -B -m clockplan.reserve.kit
~~~

The [tests](test_cohort.py) compare 2,000 small menus with literal enumeration and another 100 menus with and without retained settings. They exercise a nonempty split proof, wrong budgets, changed cases, forged observations and the standalone checker in an empty directory. The kit test checks all 14 archive members against source and exercises the deployed application. Add `--exact` for identical compressed bytes on a matching build host.
