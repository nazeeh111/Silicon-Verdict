# Can two existing control bytes flag a unanimous wrong result?

This extension was designed after seeing the shared logic counts, the successful exhaustive arithmetic checks and a planted, local data fault in the proof harness. We have inspected potential register candidates for the direct input echo. We have not evaluated inversions of the 41 shared outputs. Keep the [primary test](shared-plan.md) intact.

## Auxiliary hypothesis

The full pin read contains an operand echo at address 0 and an inverted echo at address 5. Each is driven from the same held input as the arithmetic lanes. This extra observation is free after accepting the standard read. Predict that whenever an intervention in the primary experiment makes all eight arithmetic lanes agree on an incorrect answer, at least one of these echoes will differ from its own reference. Alternatively, a shared arithmetic node may lie downstream of the echo split. Treat an image without unanimous errors as uninformative for this prediction. The result describes the deterministic intervention, even if it refutes the prediction. A passing internal consistency check cannot replace the known arithmetic answer.

## Test

Keep all inputs, images, interventions, observation points and independence checks of the primary analysis. For each physical register with a matching echo history on the original four transactions, check its complete one-step update under the same conditional controller inputs as for arithmetic. Both controls clear on reset, take the operand at broadcast or an addressed private write, and hold at counter arm and unrelated private writes. Every capture, including mask zero, samples A at 0 and the eight-bit complement of A at 5. Require one valid assignment per control bit without using those assignments to break ties between arithmetic bits. Stop on other burst state in a selected control's support or any control which fails its update. This additional functional test is outside the signature-only assignment problem.

For each prescribed single update and perturbation count the number of wrong unanimous outputs with an incorrect direct echo, with an incorrect inverted echo, and with either or neither. Retain denominators and the first counterexample in A + 256 Q order. Check against an independent evaluator. Keep both arithmetic and echo-error counts, including zeros. No additional sites in the intervention set, no additional pulses and no estimate of physical failure probability.
