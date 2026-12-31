# A one-pin change to the bypass

[Comparison plan](plan.md) · [Predictions](forecast.json) · [Exact staging hashes](projects.json) · [Mapped networks and checks](maps/) · [Why the control matters](../../../bench/carrytile/orders/controls.md)

A faster bypass could let a lab check the output registers at the clock interval used for arithmetic. We change which stage drives the bypass AND gate while keeping the arithmetic buffer attached to stage 112. **Only one gate input differs between the two standalone mapped networks in each order.** Digital addition alone cannot distinguish the stages.

[See the four routed macros](layout.md). Each passes the original logical and single-macro checks. The [directional timing test](outcomes.md) found that stage 108 met the 250 ps clearance objective in all twelve comparisons. The population target for a shared clock failed. At typical a common request reaches one in 8,388,608 inputs. Allowing separate requests reaches one in 128.

**[Explore the timing windows](https://nazeeh111.github.io/Silicon-Verdict/bypass/)** · [Save the self-contained HTML](https://github.com/nazeeh111/Silicon-Verdict/raw/main/docs/bypass/index.html) · [Independent clean replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52527423533)

The page includes all directional period tables and solves the two-order test in the browser. Set the clock difference to 33, 34 or 223 ps to inspect the typical-corner breakpoints. These settings explore a later question. The original common-clock objective used zero separation.

**[Can the clock pin reveal what changed in the tree?](clock_charge/)** In a separate capacitor model, fixing the pin difference still allows the whole-tree change to have either sign on all four layouts. [See the eight-wire result on the routed design](clock_charge/clock-map.svg) and [verify its minimum independently](clock_charge/audit.py).

## Before routing

The selection rule estimates stage time from the difference between the first and fourth reference taps. For the 36 combinations of earlier layout, corner and starting carry, it estimates the smallest arithmetic time minus the largest bypass time. Positive clearance means that a bypass would meet setup whenever even the shortest nominated arithmetic time passes, subject to the same allowances.

| Stages earlier | Smallest forecast clearance across the historical groups (ps) |
|---:|---:|
| 0 | −2056.232 |
| 1 | −1384.553 |
| 2 | −712.875 |
| 3 | −42.560 |
| 4 | +275.051 |

The additional design target is 250 ps. Four stages suffice in the historical extrapolation. Both new configurations drive the bypass directly, taking the signal at stage 112 or 108. The original F designs drove both paths through a buffer. Replacing that connection can change loading, so the new direct connection at 112 is the matched control.

| Lane zero | Bypass tap | Mapped cells | Summed area (µm²) |
|---|---|---:|---:|
| Direct | 112 or 108 | 1,414 | 19,695.2742 |
| Neural | 112 or 108 | 1,413 | 19,642.2786 |

These are independent cell maps before place and route. The reader compares all 142 next-state bits and 24 outputs against an integer carry recurrence. It also checks both branch paths, each of the sixteen tap paths and all register identities. Moving the tap one stage earlier in memory passes the Boolean test and fails the structural test. Suppressing either gate yields a counterexample in each lane.

## Replay

From the project root, use Python 3.12 or later. The first three commands inspect existing data. The last two use the pinned Icarus models to simulate the original 2,906 trials per design. To map again with the pinned Yosys build, pass a new folder with `--out` to the mapping command. Compare the netlist digest and tool version for each label.

```sh
python3 -B -m asic.carrytile.early.stage
python3 -B -m asic.carrytile.early.mapping
python3 -B -m unittest -v asic.carrytile.early.test_stage
python3 -B -m asic.carrytile.early.simulate --model rtl
python3 -B -m asic.carrytile.early.simulate --model mapped
```

The four alternatives retain the F protocol and the same top name. Their logic and status cannot identify the physical connection. Verify the manifest, routing and project selection separately. This is pre-silicon work. Hardware use and fabrication remain on hold.
