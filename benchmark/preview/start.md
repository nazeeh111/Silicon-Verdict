# SV Open 01 · Offline starter

Choose a circuit and forecast whether it will beat direct synthesis. This kit checks unsigned byte circuits on all 65,536 pairs of inputs. It sends nothing and performs no timing measurement. Use Python 3.10 or later. Run the commands from this unpacked folder.

## Try one entry

```sh
python3 -B benchmark/preview/review.py
```

Expect the worked graph for `(3a + 5b) mod 256`, a forecast of 350,000 parts per million (35%) and 65,536 checked pairs. Its receipt includes the SHA-256 of the input bytes and of the generated Verilog. The example is excluded from the competition. Running this check leaves no submission folder.

## Make your own design

1. Open `docs/studio/index.html` in a browser. The circuit editor, checker and commands work offline. The links to the project and current rules need internet access.
2. Choose an arithmetic or filter target. Inputs 0 and 1 are the unsigned bytes a and b. Each line adds a result, starting at index 2. The last result is the output. All arithmetic wraps to eight bits. For example, `sub 0 1` on inputs 0 and 1 returns 255. Replace the practice graph with your own design.
3. Give the entry a new ID, a public handle and a version. Declare human, conventional, model or hybrid authorship accurately. Choose a stage and forecast both periods in whole picoseconds and the probability of a strict win. A tie does not count as a win. The editor converts percentages to parts per million.
4. Download the JSON file. Inspect exactly what will be public. Run the independent command below on your file. Substitute its actual filename and three public fields. If the editor displayed a digest, add `--sha256` followed by that value. Use a fresh folder for `--out`.

```sh
python3 -B benchmark/preview/review.py my_fir.json --public-fields my_fir public_handle v1 --out review
```

With those example identifiers the only file in the new folder should be `review/entries/my_fir.json`. The reviewer checks the bytes, field values and arithmetic before writing it. A functional pass makes no timing prediction of its own.

### Starting from a model reply

`python3 -B benchmark/propose.py fir35` prints a prompt. You can use a model you already have permission to use. Save the response as JSON with only `nodes` and `forecast`. The commands below use the supplied example reply to demonstrate the import and review. Use a new reply, name, handle and version for real work. Keep generated prompts and replies local unless you intend to publish them.

```sh
python3 -B benchmark/propose.py fir35 --reply benchmark/example/reply.json --id example --creator Codex --version GPT-6 --out scratch
python3 -B benchmark/preview/review.py scratch/entry.json --public-fields example Codex GPT-6
```

## Enter through GitHub

Check the [current rules](https://github.com/nazeeh111/Silicon-Verdict/blob/main/benchmark/README.md) and [existing names](https://github.com/nazeeh111/Silicon-Verdict/tree/main/entries) when online. This starter contains no entrant list and cannot detect a later name collision. Only submit material you may license under Apache-2.0.

In your fork, add only `entries/<id>.json` and open a pull request to the competition. Keep the downloaded bytes unchanged. Describe the source, generation budget, tools, relevant prior results and any model assistance in the pull request. Exclude private data, credentials, executables and unpublished research. Neither this kit nor a passing check submits an entry.

The FPGA routing track concerns model estimates. The ASIC layout and fabricated-device tracks require separate, later freezes. No physical selection, external testing, funding or access is promised. Report reproduction problems through the [public GitHub call](https://github.com/nazeeh111/Silicon-Verdict/issues/2).

## Recheck the validator

```sh
python3 -B benchmark/preview/test_review.py
python3 -B -m unittest discover -s benchmark -p test_entries.py
```

The test files and worked examples are public fixtures. The optional hardware toolchain is outside this kit. Use the full project for synthesis, routing or a scored research round.
