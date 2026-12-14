# Follow-up on the initial operating point

The first KLU runs at the typical corner on the 36-register circuit all stopped at diagnostic validation. The [classified job messages](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49394047489) include a singular-matrix warning, gmin stepping and output rows. The partial archives do not resolve the ordering of all warnings. None supplies accepted voltages. This follow-up was specified before any changed-startup trial. Leave the original rejections intact.

## A solver change with a paired control

For each case of the [KLU comparison](matrix.md), use the same circuit and resolution with `.option klu noopiter`. In the [ngspice 46 manual](https://ngspice.sourceforge.io/docs/ngspice-46-manual.pdf#page=318), NOOPITER moves directly to conductance stepping. The [pinned implementation](https://github.com/danchitnis/ngspice-sf-mirror/blob/ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6/src/spicelib/analysis/cktop.c#L38-L83) still requires convergence. This skips the first operating-point attempt. It does not impose register values, skip the DC solution or alter the transient step or tolerances. The first attempt may have produced the warning. The cause remains uncertain.

Keep the original startup diagnostic checker unchanged. In addition, require one direct KLU selection, explicit successful dynamic gmin completion or the existing checked true-gmin recovery, the initial transient solution and data completion, in order. Decline any further singular warning, source stepping, unresolved diagnostic, malformed input or missing end marker. Retain the sequence of recognized diagnostic categories even on failure.

Test the original typical pulse and the guard with the smaller network first. If the solver executes, continue with the entire fixed set of 18 assignments. Never substitute results across solvers for a matched load contrast. Compare the 36-register trials with the original accepted Sparse results under the [paired criteria](matrix.md) before interpreting a full-bank result. Show diagnostic or control failures and keep the related comparisons withheld.
