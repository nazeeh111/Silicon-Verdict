# Contributing

- **Design and prediction** — [SV Open 01](benchmark/README.md) accepts a single JSON graph and forecast in a GitHub pull request. [Try the offline starter](docs/downloads.md#prepare-a-competition-entry-without-cloning) before sharing a file.
- **Independent replication** — [Choose a verification level](docs/replicate.md). Attach a public receipt to a GitHub issue, including contrary or inconclusive results.
- **Engineering** — state the failure, smallest reproducer, evidence tier and expected result. Keep raw observations append-only. New work on the evaluation pipeline should include a negative control.
- **Hardware** — do not submit to a shuttle, contact a lab on anyone's behalf, purchase equipment, program a board or alter calibration as a side effect of a build. A simulation, FPGA timing estimate, programmed device and manufactured ASIC each need different evidence.

Submissions must be yours to license under [Apache-2.0](LICENSE). Strip personal paths, equipment serials where identifying, credentials and private links. Do not attach proprietary PDKs. Use a fresh work directory when replaying unfamiliar inputs. The supported contest format is data only. Review the evaluator in the base commit before running it.
