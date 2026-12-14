# What the local model contributed

[Source lock](records/issued.json) · [All prompts and responses](records/digits.json) · [Arithmetic and rotation check](records/generation.json) · [Runtime](records/runtime.json)

The [public source commitment](https://github.com/nazeeh111/Silicon-Verdict/commit/0e207060c422266be5602023ebc0779365f2b3a5) predates the first new tool run. Each of 32 byte filters has nine labels. Of 288 program texts, 252 are distinct by SHA-256. The 32 digit programs are each distinct from the other eight sources for that task. This is an identity test at the source level. Synthesis may produce equivalent topologies from different descriptions.

The model received the coefficients, the earlier digits and four labeled alternatives. Each queried bit has two or four distinct continuations. Prompt order rotates the labels. Higher logits favor a continuation. Arithmetic constraints set forced digits without a model call. That happened at bit five on every task. Bit seven always follows a fixed convention. A deterministic compiler balances the selected terms, emits Verilog and checks all 65,536 inputs. The other eight labels share the same arithmetic checker. All choices and model outputs use the original [protocol](plan.md).

| Cohort | Tasks | Decisions | Two distinct options | Same digit in all rotations | Combined choice differs from first | Text tokens |
|---|---:|---:|---:|---:|---:|---:|
| Reference draw | 24 | 116 | 47 | 8 | 57 | 70,128 |
| Deliberate search | 8 | 38 | 19 | 2 | 15 | 22,844 |

Of the 616 individual rankings, A came first 458 times, D 151 times, C six times and B once. B and D are equally often assigned the same mathematical options across the four presentations of a choice. This pronounced label preference limits interpretation. Rotating the menu can cancel a constant additive logit offset. Context-dependent effects can remain. The [decoder audit](responses.py) adds the printed decimals separately, compares winners with the floating point code, checks all offers and reconstructs both coefficients. There were no equal winning sums with a different arithmetic pair. The 154 constrained decisions belong to the same decoder trajectory across 32 tasks. The four rotations do not supply four independent model draws. We make no claim that the model understood timing.

## Reproduction

From the root in Python 3.12 or later, the first two commands recompute the 120-task forecast and all 288 exact programs, then verify the responses without weights or model execution. The third runs corruption checks.

```sh
python3 benchmark/unmapped/issue.py --check-frame --exhaustive
python3 benchmark/unmapped/responses.py
python3 benchmark/unmapped/test_responses.py
```

For a fresh inference attempt, obtain the [Qwen3 0.6B GGUF](https://ollama.com/library/qwen3:0.6b) with exactly the weight digest specified in [the runtime file](records/runtime.json). Keep the model file outside Git and supply its path as `GGUF`. Use a new, empty run folder. The recorded build uses Apple Clang on arm64 macOS. The repository supplies the CPU build settings, driver source and executed binary hashes. Paths embedded in the dynamic linker configuration can change binary hashes. The two repeated smoke responses match within the native build. They agree in top choice with the [earlier x86 run](../recoding/choices.json), with different logits. A fresh backend is a separate observation. Preserve all differences.

```sh
git clone https://github.com/ggml-org/llama.cpp.git build/llama-src
git -C build/llama-src checkout --detach 1579b02545274244eb159d204218d8dfab37baf0
bash benchmark/unmapped/native.sh build/llama-src build/native
python3 benchmark/unmapped/digits.py --model "$GGUF" --score build/native/score --out build/digit-repeat
cmp build/digit-repeat/digits.json benchmark/unmapped/records/digits.json
```

Use the actual `--out` directory only to resume its own interrupted run. The driver checks each existing prompt and retains a batch only after a complete response. The published inference has no paid API call. Qwen3-0.6B is a small local model. The deterministic proposals from the GPT-6 development session have a different role. These observations cannot rank frontier models against one another.
