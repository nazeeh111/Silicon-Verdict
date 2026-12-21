# Does changing the preload move a transistor-level arrival?

The [operand exchange](../../../bench/carrytile/preload/) changed 63,976 settled values in the routed pin survey without changing which measured-in-simulation paths passed the static direction and side-stability tests. We subsequently inspected the eight arithmetic endpoints selected for Table 5 of the paper. For those particular paths, neither through nor side pin assignments changed between the original and new pair at the settled instants. We have inspected the gate and parasitic inventories. We have not generated or run these transistor transients.

## Fixed numerical question

For each of the two one-tile Direct and Neural layouts, use the original and revised preloads for the falling-carry inputs with 31 and 32 propagating low bits. Keep the arithmetic branch enabled and the bypass disabled. Table entries below are zero-based result bit indices in **physical lane order**, fixed using the previously reported typical-corner comparison. Keep the same indices when changing the library view.

| Layout | First lane | Second lane | 31 low ones | 32 low ones |
|---|---|---|---|---|
| carrytile | Direct | Neural | 30, 31 | 31, 30 |
| carryfliptile | Neural | Direct | 31, 29 | 30, 31 |

Use all three high bits in both lanes as voltage checkpoints. For the two nominated bits, compare the interval from the ideal branch input crossing half supply to the final half-supply crossing of the destination register D node in the correct direction. Require a stable initial value and final value, each within 20 percent of the correct rail, and record every threshold crossing. Preserve endpoints with multiple crossings separately and do not turn a missing crossing into a delay. This is an isolated propagation question. No capture edge is simulated.

Prediction for the typical view at the finer numerical setting: all eight selected delays change by less than 5 ps in magnitude under operand exchange. Also report the change of Direct minus Neural at fixed layout and input class. The 5 ps band is a chosen sensitivity level, not a confidence interval. There is no prediction for a clock limit, a manufacturing effect or the ordering of a larger uncut circuit. The fast and slow views are robustness checks.

## Electrical boundary

Start from the original routed Verilog, its nominal SPEF and the pinned IHP SG13CMOS5L schematics and device models. For a layout retain the union of the combinational predecessors of D bits 29, 30 and 31 in both lanes. Stop at every register output, external input and the output of the common carry-branch buffer. Retain both physical copies of the arithmetic network where they feed these endpoints, all retained control gates and each retained net's distributed resistance and ground capacitance. Include coupling between retained nets once. Ground coupling to excluded nets. Substitute the same-corner Liberty pin capacitance for omitted receivers, including destination D pins. Validate all connections, including the input-only clock loads and antenna diode, against the gate netlist. Exclude cells outside the cut, retaining their boundary loads where applicable.

Clamp the sources at their routed driver nodes. Use the actual A and Q words for each variant, enable high, reset released, command C1, data AD, settings 0F and the pending state. Apply one falling branch transition centered at 1 ns with 50 ps full-swing slew. The static sources and the supply are ideal. This omits launch-register slew, the long common delay chain, the driver's output impedance, changes at other register outputs, clocking, package parasitics, neighboring activity and supply noise. Do not add this delay to a static score.

Use the existing [ngspice and OSDI workflow](../build.sh) and [calibration checks](../simulator.py). Choose the same fast, typical and slow model, voltage and temperature tuples. End at 12, 15 and 25 ns respectively. Start with a 4 ps step ceiling and relative tolerance 0.0002. Repeat with 2 ps and 0.00005. Evaluate paired differences on both grids. Record absolute changes and sensitivity of the paired difference to refinement. Flag a nominally small change as unresolved at 5 ps if adding twice the paired refinement difference reaches the band, or if the result has multiple crossings or incomplete data. Treat disagreement in thresholds or transition signs as a failed check. Preserve failing traces and solver diagnostics. Do not substitute an endpoint.

Run the typical primary layout first to establish circuit execution. A full comparison requires 16 typical traces, four inputs per placement counting the original and exchanged versions of each operand class, in two placements and at two solver settings. With three views this is 48 traces. Archive input and library digests, graph sizes, sweep identities, raw voltage readings and solver messages. Use only public compute resources. This study requires no fabrication, lab access or spending.
