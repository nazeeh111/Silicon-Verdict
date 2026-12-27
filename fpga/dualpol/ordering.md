# Can the carry arrive after the controls settle?

## Prior information

This follow-up uses known layouts and functional observations. The
[one-edge protocol](internal.md) and its
[replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52148657973)
give all the correct register bytes. No selected pair passes the
strict test across the whole launch edge. The paired arithmetic checks
all pass. Fifteen bypass pairs pass their paired strict checks. Moving
side inputs include control signals. A moving side input can arrive
long before data. This question concerns time order in a model. It
does not retest the layout forecasts.

## Fixed analysis

Use every issued E layout, corner and carry sign, preserving all 144
paths, the probes, target definitions and signed directions. Use each
layout's original three SDF files and the matching routed netlist.
Treat the printed SDF triples as a finite timing model. Cover every
listed condition including the default, both polarities, and all three
entries. Add 0.5 ps per arc or wire end for a nearest-picosecond
rounding sensitivity and truncate lower delay limits at zero. Do not
borrow unprinted precision. Include clock insertion and clock-to-Q.
Use the same 250 ps uncertainty as the original screen as a separate
relative reserve against the ordering gap. No distributional averaging
or independence assumption is permitted.

Consider an isolated first C1 launch, previously settled, with no
further input changes or second clock edge during the tested interval.
Reset stays inactive. Start from the preloads, armed state and constant
command and data in the archived probe. All other state takes the
values implied by the complete reload. On this edge the pending flag
rises, armed falls and previous takes the initial carry. Check this
state change against the netlist. Use no inferred timing from the
zero-delay snapshots.

**First test.** Find a separating interval across the 64 lane data
inputs. Locate the carry inputs to both branch isolation gates and
prove that deleting these two incoming connections cuts every
combinational path from the launching carry Q to the 64 D pins.
Verify that the upstream chains are buffers. Lower-bound the first
possible arrival at either cut input, including all interconnect
since launch. Independently upper-bound the last possible effect of
any other launching register or primary data input on any of the 64 D
cones with those connections held fixed. Allow all noncarry registers
to launch, including registers known static for this test. Allow data
inputs to change by time zero. Use a longest structural path bound,
including inactive branches. Check that no unmodelled clock, missing
arc, extra driver or loop enters the calculation. Retain the maximizing
chain and the two early chains. A layout and corner pass only if the
early bound exceeds the late bound plus 250 ps. The forecast is a pass
in all twelve cases. A missing calculation is indeterminate.

**Second test.** Compute the settled network with post-edge controls but
the old carry. Compare this state with the held trial at every probed
pin. Re-evaluate the network with the new carry and with a free carry.
Verify pre-edge, held and post-edge values against the cell simulations.
For free carry propagate sets of Boolean values through each gate,
allowing independent values on reconverging fanout. Require the reported
directions at every listed pin and a constant singleton set at every
side input of each chain. This sufficient test can reject a valid path
where reconvergence makes the bound loose.

For the time-ordered count require the separating interval and both
lane witnesses. Count arithmetic, selector-tagged arithmetic and bypass
separately. Tabulate agreement with the paired strict result. The
forecast is that all 24 arithmetic pairs for either setting pass and
that the time-ordered bypass count equals the 15 paired strict passes.
Report any different pairs even if the counts agree. Also distinguish
a bypass traversing its own signed trajectory from matching the two
desired arithmetic directions. Keep common and split preloads separate.

## Scope

The delay assumption is that no cell or wire event occurs later than
the last causal input change plus the corresponding upper envelope,
or earlier than its cause plus the lower envelope. Each buffer passes
an isolated stable step. This is a bounded digital model of the printed
files. It excludes additional clocks, unsettled reset, noise, crosstalk,
inertial pulse-width effects on interacting inputs, voltage droop, and
continuous process or temperature variation. The bounds concern the
first launch. They do not certify the second edge, setup margin,
glitch-free operation, timing signoff or the behavior of a device.
