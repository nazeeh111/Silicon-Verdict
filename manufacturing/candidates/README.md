# Independent rebuilds of the two short-listed layouts

These are archived engineering artifacts for inspection. No purchase, submission, or physical testing is authorized. The primary stream, repeat stream, comparison, and diagnostic reports remain individually accessible.

| Layout | First implementation | Repeat | Immutable action archives | Gate reads per run | Changed GDS timestamp records normalized |
|---|---|---|---|---:|---:|
| Johnson counter, DELAY 4 | [48941617128](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48941617128) | [48952028363](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48952028363) | [Original](counter_two.zip) · [Repeat](counter_two-repeat.zip) | 16,717 | 54 |
| Johnson and input mux, AREA 0 | [48945894384](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48945894384) | [48952038557](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48952038557) | [Original](dual.zip) · [Repeat](dual-repeat.zip) | 24,909 | 43 |

All six builds across these two layouts and [SV1](../sv1/reproduction.json) passed their individual prechecks. In **each pair** 80 of 96 files are byte-identical including all three corners' max and min reports, OASIS, LEF, DEF and gate netlist. Comparing the 16 remaining files after accounting for timestamps, build identifiers and execution time left no unexplained differences. This count concerns the 96 archived outputs. Source ZIPs include a snapshot of the website, which changed between runs. The [comparison](reproduction.json) lists those changes separately. The RTL, constraints in the source configuration, pin assignment, operating guide and license matched exactly. Reruns use the same flow and are maintainer reproductions. No third-party adoption is inferred.

The GDS comparator walks every record and zeroes only date fields in BGNLIB and BGNSTR. It keeps the data, records and order intact. A normalized match establishes repeatability under this comparison, with no claim about correctness of a shared input or flow. The original unmodified GDS SHA-256 in the [forecasts](../predictions/) identifies a particular stream. A repeat file with a different timestamp does not inherit that freeze.

## Reproduce

From the repository root with Python 3.12 or newer, use

```sh
python3 -m manufacturing.records
python3 -m manufacturing.rebuild
python3 -m unittest discover -s manufacturing -t . -v
python3 -m manufacturing.kit --out build/review-kits
```

The two verification commands use no network. Four pinned manifests, four original workflow ZIPs and [content-addressed reports](reports.zip) reconstruct the complete 96-file comparison for each of the two additional designs. To recover them independently from the public evidence commits use `python3 -m manufacturing.rebuild --fetch --restore build/new-records`. That directory must be new. The original action ZIPs must match exactly. Individual uncompressed report digests are compared independently of ZIP compressor versions. A git fetch is needed only for a checkout missing the pinned evidence objects.

The review generator checks the primary workflow ZIP against the selected netlist, GDS, extracted interconnect, and staging source. It writes the unchanged original, standalone hardening source with a manual workflow, simulation harness, implementation record, forecasts, reproduction comparison and operator references into each review ZIP. After extracting one, verify its published digest, then run `shasum -a 256 -c SHA256SUMS` inside it and `make` in `source/test` with Icarus and Python available. The operator references assume the full repository when running a bench procedure. The command `python3 -m manufacturing.kit --gate` exits with status 2 while mandatory engineering and approval steps remain open.

## The unavailable register timing summary

The combined design's final tool metrics contain the literal `Infinity` for overall register-to-register setup slack and for each of three library corners. Treat all four as unavailable. In every corner of that design all 408 startpoints in the normal max path report are primary inputs. The summary cannot establish an unbounded margin or even identify the slowest register launch. The aggregate all-path setup and hold checks must still be finite and passing. The verifier preserves nonfinite fields as distinct tagged values in the comparison, so a missing field, a finite value or a string substitution cannot silently pass.

Use [the dedicated timing analysis](../comparison/) for the experiment. It explicitly requests paths between register pins, repeats with stable control inputs and separately tests UI0-to-D timing on the mux designs. These are conditional, model-based estimates. Check whether the selected transitions actually exercise the reported paths in [the functional audit](../../characterization/exercise/).
