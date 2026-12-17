# Reading the five-probe experiment

The [public freeze](https://github.com/nazeeh111/Silicon-Verdict/tree/13a2979749a63b0a5030a97af8c45654d4c1ef9d/characterization/monitor) fixes the hypotheses, 100 circuits and training labels. This implementation note accompanies the scoring code. The [plan](plan.md) governs the study. All observations concern transistor models of two known layouts. Only the selected bits are prediction targets. Reusing the same guesses against complete bytes is a diagnostic.

## How to audit the reader

```sh
python3 -B -m characterization.monitor.decks --forecast-only
python3 -B -m unittest -v characterization.monitor.test_readout characterization.monitor.test_independent characterization.monitor.test_decisions
```

The tests inject invented voltage histories, bad control transitions, changed rail signs, lost observations, disagreement between resolutions, missed guards and a nonmonotone response. The original program and the [second reader](independent.py) calculate all 600 expected register states. The second uses the closed form `546A + 625Q` modulo 256 after two captures. The recorded states include the actual 124 bits. The four fixed high bits of the status byte have no storage sites.

The [importer](verify.py) takes the exact public run and archive commit. It checks ancestry, acquisition code, model and simulator identities, the selected solver diagnostics, the original decks, all channels and the per-file hashes. It recomputes both readings from every time series before retaining a compact projection. Repeating the integral using decimal trapezoids on a clipped time grid must match the signed answer within 0.5001 aJ, allowing for integer rounding. The second pass on rounded sample triples flags exact threshold printouts for full waveform review. A static compact replay does not perform the raw voltage checks.

### Scope of the workflow identity check

During the simulation campaign, [933af782](https://github.com/nazeeh111/Silicon-Verdict/commit/933af7828a1eba59a833b7674207a00e5e905c89) added an unrelated GDS corner check to the common dispatcher. The first verifier compared the whole dispatcher byte for byte. The amended check permits only the original file and that one additional digest. It removes the separately gated `process-corners` additions and requires the remaining bytes to match exactly. The acquisition program, models, registered inputs, timeout and all readout and scoring rules are unchanged. Every run retains its actual Git revision.

## How to interpret a result

- For each primary spacing, reject the entire cut if a guard in that assignment fails or a control in the five observations fails. Unknown arithmetic bits can be local. Any trusted failure disproves the corresponding method's all-pass claim. Missing readings alone cannot refute it. One contradictory set refutes the joint prediction. Exact support requires six out of six.
- A descriptive grid comparison enumerates monotone completions. A method can first pass at low, middle, high or beyond those three cuts. A shared index remains a tie. These are within-assignment categories, since the layouts have different grids. The program suppresses the joint grid comparison when a valid lane or suite passes at a smaller spacing and then fails at a larger one. A grid index cannot identify a continuous frequency or resolve two methods in the same category.
- For the held-out score use the four new words and three private spacings. Each word needs its own valid guard, independently of the other four words. An invalid point contributes eight unavailable labels at that spacing. For the paired change in lane errors, the same missing truth applies to both forecasts. If both forecasts agree, no completion can change their difference.
- The decision unit is a method on a particular word and spacing. Either copy failing is enough. The lower limit on failures counts known failures. The upper limit also includes unknowns. A fixed choice's minimum excess is its lower limit less the smallest upper limit of a distinct rival, floored at zero. The maximum uses its upper limit less the smallest rival lower limit, again floored at zero. These limits are sharp when missing outcomes are free. Tests check all four-method combinations on a small integer grid. The two assignments contribute separate costs before addition.
- The selected method cannot be changed after the outcomes arrive. Compare every frozen policy with every fixed conventional method. Training used earlier simulations on the same gates. A result may reveal a bad forecast on new words and still say nothing about unseen circuits, a new process or a chip.
- Rail integrals cover the whole bank from 250 ps before launch until 3,000 ps after the second edge. A paired value subtracts sham from private at the same low spacing and numerical setting when both pass control checks and the word's guard passes. The diagnostic includes switched pins. It cannot be used as isolated arithmetic energy.

This study does not authorize physical testing, submission or spending. Keep any future board and silicon evidence in their own registrations.
