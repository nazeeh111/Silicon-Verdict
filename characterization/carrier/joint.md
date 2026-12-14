# Does the terminal approximation survive a coupled load and a wider circuit?

Prior information includes all primary [delivery results](delivery.md), the [original sweeps](../transient/capture-plan.md) and the preparation diagnostic. The revised core sweeps and [one-way replays](cascade.md) have been dispatched. No joint solver outcomes have been examined. This follow-up addresses two limitations of a predefined voltage source into a 36-register closure. Neither the source nor the inactive neighbors in that experiment can respond to receiver current.

## Selection and circuits

Use the **project-era pad, higher passive score** (historical stub 34). All three nominal pairs reached this terminal. It has the smaller of the two first high widths in FF. Neither the wiring nor placement represents a future slot. Keep existing passive mesh, IO and cell models. Remove exactly one lumped project termination. Merge its node with the project SPEF primary clock, including its distributed load and first buffer. No ideal clock waveform or additional capacitor at that interface. Retain the other historical loads and the preparation transitions in this same deck. Non-clock macro signals still have ideal sources. The supplies are ideal. This is a hybrid of historical routing and a new project.

Compare two prespecified closures with identical external drive, control commands and carrier geometry.

* `slice` retains 36 registers in 458 project cells and 3,296 transistor instances, as before.
* `bank` retains **all 124 registers**, 2,247 cells and 17,358 transistor instances in their backward closure. Include every inter-lane signal coupling in these nets and load the omitted fanouts as before. This still omits the activity of the output selection tree, the rest of the die, non-clock pads and package, supply bounce, mismatch and jitter.

## Inputs and sequence

Use 150 ps linear ramps at the pad, with midpoints in ps. Three preparation rises occur at 1,500, 14,900 and 28,300, each 1,000 ps high. Release reset and apply load data 2 and command 31 at 6,900. Present A = 205 and clear with command 48 at 20,300. Present command 47 at 33,700. Keep these input slopes at 50 ps. All changes are 5,400 ps after the preceding external rise. Require every preparation pulse to finish at the project terminal before the next data change. Begin the test pair at 41,700. Use the same high-time formula as [delivery](delivery.md). Test the wide 5,000 ps separation and the nominal center from that plan. End 6,500 ps after the second external rise.

Begin with TT at nominal resolution in both closures and both periods. Repeat the TT probes with the refined mesh and tighter solver. Attempt the same two closures at FF and SS, retaining incomplete runs and explicit limits. The primary comparison is at TT. To control compute, one wide guard per closure and corner uses nominal resolution. The tighter probe is a sensitivity check. One solver uses a 40 µm maximum subdivision and 6 ps maximum step. The other uses 20 µm and 3 ps. Keep both relative tolerances from the carrier test. Timeouts, incomplete startup and unavailable jobs are missing evidence only.

## Observable and denial rules

Apply the [delivery](delivery.md) criteria at the project pin. Check the independent pad stimulus and pulse counts at every local clock. Use the [two-read rule](../transient/capture-plan.md) aligned to the **actual** project rising edges, reporting separation and widths. Require all retained preloads, states 100 ps before their respective second local rise, both reads of all 28 reference bits, successful preparation clocks, low idle monitors and adequate read coverage. Check the same four targets and their four low bits. Record every other arithmetic bit separately, including errors and ambiguity. Never infer capture from a signed margin. A wide guard must pass for every retained bit. The main comparison concerns the two bits of each selected lane. Do not count an incorrect neighboring arithmetic bit as a reference fault, and do not claim a correct word from a successful bit.

Require the same primary classifications in nominal and tighter solutions. Show all changes of low or target state, qualification, and any nominal versus fine differences exceeding 10 ps in the delivered pair's interval, high widths or intervening low. Compare both closures with the one-way coupled-source surrogate at the same site, corner and pad. Distinguish an actual closure contrast (same joint external stimulus across closures) from a change between the one-way and joint models, which also changes the preparation. Use no results here to tune another case without identifying a follow-up.

One timing point per corner plus a guard cannot establish a threshold, a process distribution, a representative speed advantage or a manufactured result. The finite comparison is a test of measurement feasibility under stated assumptions.
