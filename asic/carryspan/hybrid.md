# Fewer clocks for a complete signed diagnostic

**28,248 modeled ASIC bus clocks** cover the signed endpoint requirements across eight routed designs. Choosing the better of all broadcasts and all private writes separately for each layout and launch direction costs 34,968 clocks. The difference is 6,720 clocks, or 19.2%. This compares schedules for the same physical designs and checks. There is no measured time, energy or circuit speed result.

[Objective](mix-plan.md) · [Certified schedules](records/coverage/mixed/trial-book.json) · [Routed replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50624434658) · [Score](records/coverage/mixed/score.json) · [Independent reader](verify_mixed.py)

The [pure schedules](signed.md) minimize the number of trials for either loading strategy. A broadcast loads one word into all lanes. Private writes can cover many requirements at once, but cost more clocks. For example, on a rising launch in the smaller primary layout, 29 broadcasts use 2,552 clocks and 24 private trials use 2,688. Sharing 19 broadcasts and five private trials needs 2,232. Each trial includes both arithmetic and bypass readouts.

## Results

The launch columns show broadcast + private trial counts. Clock totals include both signs, three reset edges per transaction and a full read of every register. Each schedule covers the union of three timing corners. A missing strict case has no selected input whose off-path gate pins all have a stable certificate.

| Layout | Rising | Falling | Better pure clocks | Mixed clocks | Saved | Missing strict cases |
|---|---:|---:|---:|---:|---:|---:|
| carrysquare | 16 + 6 | 7 + 1 | 5160 | 3992 | 1168 | 920 |
| carryflipsquare | 14 + 7 | 2 + 2 | 4400 | 3504 | 896 | 914 |
| carryseven | 17 + 5 | 7 + 1 | 5160 | 3936 | 1224 | 917 |
| carryflipseven | 16 + 6 | 3 + 2 | 4600 | 3688 | 912 | 918 |
| carryspace | 19 + 4 | 6 + 2 | 5040 | 4056 | 984 | 916 |
| carryflipspace | 14 + 6 | 3 + 1 | 4224 | 3272 | 952 | 923 |
| carryspan | 19 + 5 | 4 + 7 | 3784 | 3368 | 416 | 24 |
| carryflipspan | 7 + 6 | 13 + 0 | 2600 | 2432 | 168 | 12 |

Of 16 sign and layout groups, 15 saved clocks. Falling carry in the smaller reverse layout needs 13 trials even with private writes, so using broadcasts alone wins there. The primary and exchanged order of a pair can behave very differently.

The two fanout exclusions, carryflipsquare and carryflipseven, remain in the eight-layout table. With those two removed the counts are 21,056 versus 25,968 clocks over 7,680 paired cases. All designs remain on hold. The schedule study was specified after inspecting these layouts. It is an engineering comparison on known data.

## How to check the minimum

For a word Q and A zero, classify Q by its first zero bit starting at the low end. The all-ones word is class 32. The [sign condition](side-results.md#the-sign-test) selects either one exact class or a lower bound on that first zero. Each lane must exercise bit 31, which forces class 31, class 32 or both. Those classes automatically satisfy the shorter all-ones prefixes.

Let each lane have a set of required classes. After choosing B broadcasts, remove those classes from every set. P private trials suffice exactly when each remaining set has size at most P. Combining the lists by position constructs the trial sequence.

For the lower bound, give lane i a nonnegative integer weight wᵢ. Give each required class the sum of the weights of the lanes that demand it, capped at two. Each broadcast pays for at most two credits. Each unbroadcast class consumes a private slot in every lane requiring it. The two contributions bound the total as follows.

```text
sum over classes c of min(2, sum of w_i for lanes i needing c)
    <= 2 * B + P * sum over lanes i of w_i
```

For each private budget, a weight vector in {0, 1, 2} exhibited here rules out one fewer broadcast. The witness sequence attains the bound. These prices need not suffice for an arbitrary future assignment. The solver fails closed if its bounds do not meet. There are 244 budget certificates. Every winning sequence has strictly smaller initial cost than the other points on its frontier and uses a minimum number of transactions. Adding the same nonnegative setup overhead per transaction cannot change the winner. More general protocols, including selective overwrites or reusing state between trials, have different bounds.

## Which checks passed

The [command book](https://github.com/nazeeh111/Silicon-Verdict/commit/88386eb422ac4738f5dafa22bffb564fc573fbf5) precedes the mixed replay. A separate reader enumerates 33 representatives with integer addition. It verifies each requirement from the timing reports, every dual bound, schedule, address, little-endian write, control and cost, without importing the optimizer. The [replay checker](mixed_results.py) compares each input hit with interval-valued gate evaluation and reads the simulated register replies from both implementations.

* All 456 transactions returned matching data across 17,656 bytes per implementation.
* Each of 10,752 cases had at least one qualifying paired example under the Boolean cofactor test. All 52,077 predicted hits agreed, with zero extra hits.
* Under the [registered stable-side test](README.md), 5,544 cases still lacked a witness on the selected inputs. A cofactor identifies a blocked Boolean input. It cannot rule out analog hazards or guarantee a physical launch.

From the repository root, the first three commands need only the checkout. The last two open the evidence branches and rerun the gate simulations with the pinned tools. Choose new output directories.

```sh
python3 -IB asic/carryspan/verify_mixed.py
python3 -B -m unittest -v asic.carryspan.test_hybrid
python3 -B -m asic.carryspan.mixed_results
python3 -B -m asic.carryspan.mixed_results --fetch
python3 -B -m asic.carryspan.mixed_gates --fetch --base build/repeat-gates --out build/repeat-replies
```
