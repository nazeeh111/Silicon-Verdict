# Review one SV Open 01 entry locally

[Get the 83 KiB starter without cloning](../../docs/downloads.md#prepare-a-competition-entry-without-cloning) · [Use the editor offline](start.md)

The competition takes **one JSON file** containing both a byte circuit and its forecast. From the repository root, try the excluded [worked example](../example/entry.json) with Python 3.10 or newer.

```sh
python3 -B benchmark/preview/review.py
```

The example computes `3a + 5b` modulo 256. Its forecast gives the circuit a 35% chance of a shorter routed period than direct synthesis. Expect 65,536 input pairs and a proposed path of `entries/example.json`. The command checks the exact file and generated Verilog digests against the [reference](../example/receipt.json). It leaves no review folder by default. Keep this example out of the standings.

## Inspect the file you intend to share

Use a download from the [local editor](../../docs/studio/index.html) or the `entry.json` produced by the [offline importer](../README.md#models-and-reproducibility). In the command below, substitute your file and its exact public ID, creator handle and version. Use a fresh output directory.

```sh
python3 -B benchmark/preview/review.py build/submission/entry.json \
  --public-fields my_fir public_handle v1 --out build/review
```

- If the editor displayed a SHA-256, append `--sha256` followed by that digest. Even changing the line endings will fail this comparison.
- Inspect `build/review/entries/my_fir.json`. Only that file belongs at `entries/my_fir.json` in a proposed change. The tool preserves the original bytes and leaves neighboring files, prompts, replies and logs behind.
- Check the source, credit, license, graph and forecast by hand. Periods are in picoseconds. Divide `win_ppm` by 10,000 for the percentage chance of a strict win. Confirm that every field is safe to publish. The schema rejects extra fields and the command checks the three public identifiers, but a valid identifier can still contain private information. Keep the terminal report local.
- Read the [entry rules](../README.md#enter) for authorship, disclosure and eligibility. Review the actual change separately before sharing anything.

The command checks filename collisions in the local checkout. It models a one-file addition in temporary folders using a synthetic change record and the [pull request validator](../check_pr.py). It does not inspect a real Git diff or a remote repository. The [evaluator](../entry.py) enumerates the graph on every unsigned byte pair and emits Verilog. No timing tools run. A successful rehearsal establishes neither measured performance nor acceptance. Nothing is uploaded.

Run the local checks with `python3 -B benchmark/preview/test_review.py -v`. From the full checkout, `python3 -B benchmark/preview/starter.py --exercise` verifies the ZIP byte for byte and exercises the archived editor’s Python tools in a temporary directory. The [browser test](../../test/participant.browser.cjs) feeds real downloads back into this same validator.
