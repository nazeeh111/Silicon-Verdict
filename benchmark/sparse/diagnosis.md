# After the plain adder misses

The [first inference](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51627748576) showed a discontinuity. All three learned policies missed every exact three-input full-adder relation while solving all 24 tasks that first require products. The compatibility search solved the eight plain adders. Every primary entry, including every miss, stays frozen.

This diagnostic tests whether the learned search can change its answer when the target, candidate signals and legal programs are held fixed. It is conditional on the original observation. It cannot independently confirm a model advantage.

## Manipulation

Use only the three original live signals in their original order and the same eight phase masks. Write the eight possible rows in binary order. For each k from 0 through 3, expand the first k signals into independent products of fresh bits, *before* calling the model, and pass only their three resulting truth columns. No operand of a product is available to the search. Under a uniform enumeration, each of those k signals now takes the value one with probability 1/4. All eight three-bit rows remain represented. Compare that with simply repeating the original eight rows 2^k times. Match the row count within k. As an additional control, sort the weighted rows by their three-bit value and repeat the search. Use the same upstream build, policies, beam, eight-mask batches and settings as p = 0. A uniform repeat at k = 0 must reproduce a same-job plain-adder control. Compare separately with the two earlier runs, which have already shown program drift.

A deterministic Boolean program is a function of its three live inputs. It realizes the target on an expanded table if and only if it realizes the target on all eight original rows. Check every returned program on both representations. Preserve all eight truth-table multiplicities, decisions, visits, program lists and failures. Also vary beam over 1, 4, 8, 16, 24 and 32 on the original table without changing other settings. Report success by policy, k, row ordering and beam. Compare the first program and all returned programs to the original. Report if changing uniform repetitions alone or sorting changes the result. If the weighted intervention changes success while its paired control does not, that establishes sensitivity of this solver to input representation. It does not identify a particular layer or prove that weighting alone explains the unrestricted product searches.

## Interpretation

Only the main comparison may choose integrated designs. This diagnosis cannot replace a miss or change the choices for routing. Reusing the upstream model on these related representations gives dependent observations. Do not attach independent-proportion intervals or present the best post hoc weighting as a prospective win.
