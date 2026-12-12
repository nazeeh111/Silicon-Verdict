# SV3 · When an arithmetic rewrite beats a selector

A nonadjacent signed-digit implementation reached the best estimated period on **11 of 12** previously unseen coefficient pairs, including two ties. The local Qwen selector picked the same program, Skew, for all twelve. It missed every winner. A regression learned from earlier routing discrepancies chose seven winners. An elementary operation-count rule chose ten.

[Protocol](protocol.md) · [All 48 prompts and score vectors](choices.json) · [Forecast](records/lock.json) · [Three seeds per design](records/routes.csv) · [Decisions](records/decisions.csv) · [All contrasts](records/pairs.csv) · [Results](records/summary.json)

These are iCE40UP5K-SG48 **FPGA timing estimates** with fixed pins. None of the functions in this study ran on a board. These results neither measure chip performance nor rank general model ability. In particular, the constrained selector only saw four short textual options. It could not observe mapped cost or revise a candidate with tool feedback. The cost rules saw intermediate reports.

## The choice

Evaluate `(x·a + y·b) mod 256` with two unsigned bytes. The 12 coefficient pairs are a fixed hash draw from the 75 pairs left after excluding the earlier functions from the 105 unordered odd pairs between 3 and 31. The four legal graphs are direct inference, balanced binary shifts, nonadjacent signed digits with balanced positive and negative groups, and a factorization with a shared `a+b` term. A Yosys SAT proof and a separate check of 65,536 input pairs preceded each layout. Each of the 48 routed graphs has three estimates. Twenty-five graphs have identical periods across their three seeds. Each seed contributes one timing estimate per design.

Each selector faces the same four options. The outcome is 100 times the excess of its median seed period over the best median, divided by the best median on that function. Lower is better. The common hindsight reference scores zero by definition.

| Decision rule | Best, ties included | Mean excess | Largest excess |
|:--|--:|--:|--:|
| Qwen, combine four rotations | 0 | 26.47% | 51.44% |
| Qwen, first rotation | 0 | 26.47% | 51.44% |
| Refitted discrepancy regression | 7 | 4.00% | 23.53% |
| Hash draw | 5 | 22.47% | 68.37% |
| Fewer add/subtract terms among textbook choices | 10 | 1.68% | 17.51% |
| Minimum generic depth | 5 | 8.07% | 23.24% |
| Minimum unit-delay settling time | 3 | 13.34% | 39.97% |
| Minimum LUT count | 8 | 4.89% | 30.81% |
| Direct inference | 0 | 25.77% | 65.84% |
| Binary shifts | 3 | 19.39% | 68.37% |
| Signed digits | 11 | 0.18% | 2.14% |
| Skew | 0 | 26.47% | 51.44% |

The first planned contrast, rotated Qwen minus Direct, is **+0.69 percentage points** with a descriptive paired 95% bootstrap interval of **−10.40 to +10.12**. Leave-one-function-out means span −1.54 to +4.35. The second, regression minus Direct, is **−21.78 points** [−33.55, −10.90], with leave-one-out means from −24.15 to −17.77. The comparison to Direct alone obscures the strength of the conventional signed-digit rule. The sample is small and restricted. A resample counts whole tasks, never seeds or overlapping pairs as independent tasks.

Rotation changed the winning transformation at least once on every function. A led 31 times, B four, C zero and D thirteen. The four-rotation sum and the first rotation still picked identical programs. With these data, adopting the Qwen choice is observationally indistinguishable from always selecting Skew. Letter, position and description effects are entangled. These scores cannot isolate the cause.

### Check one decision

For `17a + 19b`, Binary needed an estimated 14,183 ps, Signed 14,487 ps, Direct 16,897 ps and Skew 17,520 ps. The cost of choosing Signed was 304 ps or 2.14%. This was its only loss. At (5,17) and (9,17) the binary and signed expansions had matching generic fingerprints and tied at 12,025 and 11,852 ps respectively. Fingerprint equality is a warning about duplicate logic, never evidence of identical physical layout.

| Paired stages | All pairs, reversed / strict | Tied at either stage | Reference draw, reversed / strict | Tied at either stage |
|:--|--:|--:|--:|--:|
| Settling versus generic depth | 13 / 33 | 39 | 2 / 3 | 9 |
| Settling versus routing | 20 / 50 | 22 | 3 / 7 | 5 |
| Generic depth versus routing | 12 / 42 | 30 | 0 / 5 | 7 |

Two of 72 pairs change order across seeds. The 12 reference pairs pit Direct against a precommitted alternative. This is separate from the four-way hash selector. Its observed counts are conditional on this task population and toolchain.

## Evidence trail

[Explore all decisions](https://nazeeh111.github.io/Silicon-Verdict/recoding/) · [Clean rerun with byte comparisons](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49032363001)

1. [Registered sample and rules](https://github.com/nazeeh111/Silicon-Verdict/commit/104abf739fb757b8331dc01279bab5d20669d089) and [implementation](https://github.com/nazeeh111/Silicon-Verdict/commit/1435887e5ef3333389ba4d876ffe76a9428b0fd3) precede the [preparation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49012884736). Its [archive](https://github.com/nazeeh111/Silicon-Verdict/tree/25cf6d17ff62539086a3cf0d03c452b237c5162b) contains only pre-route features.
2. The [public lock](https://github.com/nazeeh111/Silicon-Verdict/commit/d01519565594582534ae5f856179fa33051182f0) contains the prompt results, calibration coefficients, features, every selector's decisions and file dependencies. Forecast SHA-256 is `579522465bcea680ba74116f264a26bc09b056e45daa3218daa9989cb8415f1e`. This step commits printed scores. It cannot authenticate a model on its own.
3. The [first routing run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49031453483) checked out that revision. It regenerated every feature and forecast byte before routing. All five [archived outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/27281cdd6c0fb9f49439f7d5015c47f0855a17e7) have [checksums](records/evaluation.json).
4. A second [calculation](audit.py) uses no study code. It reconstructs both hash samples and program selections, solves the ridge system by Cholesky factorization with 50 decimal digits, evaluates all 144 decisions from integer period estimates, and checks the paired intervals and 72 comparisons. This is an internal computational cross-check. No independent laboratory has replicated it.

## Reproduce

Run from the repository root with Python 3.12 or later. The first five commands are offline and require neither a model nor a toolchain.

```sh
python3 benchmark/recoding/infer.py
python3 benchmark/recoding/study.py verify
python3 benchmark/recoding/audit.py
python3 benchmark/recoding/test_audit.py -v
python3 benchmark/recoding/test_recoding.py -v
```

For full route reproduction on Linux x86-64, use a clean clone for each phase so `build/recoding` is absent. The preparation command is `python3 benchmark/recoding/study.py prepare`. To regenerate proofs and routes in a single evaluation run, use

```sh
bash scripts/ci-toolchain.sh
export PATH="$PWD/build/eda/oss-cad-suite/bin:$PATH"
python3 -u benchmark/recoding/study.py evaluate --jobs 3
```

A different netlist serialization, feature or forecast stops the run before routing. Any later outcome mismatch fails the reproduction. Preserve the diagnostic directory and identify differing inputs or tool builds. The published holdout has been opened. A new prospective test requires new tasks and another freeze.

### Optional local model replication

The selector used [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) in the [Q4_K_M distribution](https://ollama.com/library/qwen3:0.6b), the exact model digest in [infer.py](infer.py), and a CPU-only [four-token driver](score.cpp). There was one forward pass per prompt. The runner clears memory, applies the explicit non-thinking chat template and records four unsampled logits with their token identifiers. No model weights or runtime libraries are included.

[Runtime digests](runtime.json) identify the libraries in the installed macOS Ollama 0.40.22 application and the [llama.cpp headers](https://github.com/ggml-org/llama.cpp/tree/1579b02545274244eb159d204218d8dfab37baf0). This inventory was recorded after evaluation. Set `LLAMA` to that source checkout, `LIB` to the matching dynamic library directory and `GGUF` to the local file with the declared SHA-256. The original build used the x86-64 CPU backend under Rosetta.

```sh
mkdir -p build/sv3-model
clang++ -std=c++17 -O2 -arch x86_64 -I"$LLAMA/include" -I"$LLAMA/ggml/include" \
  benchmark/recoding/score.cpp -L"$LIB" -Wl,-rpath,"$LIB" \
  -lllama -lggml -lggml-base -o build/sv3-model/score
python3 benchmark/recoding/infer.py --score build/sv3-model/score \
  --backend "$LIB/libggml-cpu-x64.so" --model "$GGUF" --out build/sv3-model/new
cmp benchmark/recoding/choices.json build/sv3-model/new/choices.json
```

Changing backend, compiler, build options or model bytes can affect scores. The driver also accepts `--backend=-` for an already linked CPU backend. Check ABI compatibility locally first. Report any score, top-letter or program differences. Never replace the public lock with a reproduction.
