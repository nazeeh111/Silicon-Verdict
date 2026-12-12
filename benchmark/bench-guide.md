# Host and firmware for this exact vehicle

Run from the generated project root. The test controller uses the same bus protocol as SV1. Arithmetic and scoring are specific to the two tasks in `vehicle.json`. Lanes 2–7 and 8–13 each hold two copies of Direct, a conventional design and a graph. The second copy reverses address order. Lane numbering alone does not show placement.

## Without equipment

```sh
python3 chip_score.py self-test
python3 -m bench.rtl
python3 -m bench rehearse build/virtual
python3 -m bench summarize build/virtual/run --frozen build/virtual/prediction.json
python3 -m bench energy build/virtual/run --frozen build/virtual/prediction.json
```

The self-test checks all 65,536 input pairs and interval scoring. Icarus replays the MicroPython controller's pin operations on the emitted project. The rehearsal creates explicitly synthetic traces to exercise the archive and analysis. No timing, power, equipment availability, prize eligibility or physical provenance follows. Practice rosters cannot arm the included measurement path or enter device scoring.

## Before any deployment

Review the exact [design](../docs/info.md), [archive protocol](protocol.md), [qualification procedure](https://github.com/nazeeh111/Silicon-Verdict/blob/main/bench/README.md) and [study design](https://github.com/nazeeh111/Silicon-Verdict/blob/main/docs/learning.md). Replace the illustrative SV1 byte values with this vehicle's verified `oracle.json` and host checks. Reproduce the design review and exact GDS independently. Complete signoff, check pulse delivery and control reachability, qualify the process, operating range and equipment, obtain explicit approvals for any cost or submission, and record laboratory authorization. A signed document carries authority only after verification outside this software.

For an accepted vehicle use `python3 chip_score.py identity` to obtain the required source identity fields. Add these to a new `sv-physical-v1` two-edge prediction, preserving all lane names. Include extracted periods and features, process, exact GDS, run and role, plan hashes, and an independently audited `controls` dictionary giving reasons for every censored lane, or an empty object if all qualify. Bind the approved operating procedure, reviewed release evidence, and each selected entrant's public reaffirmation of the exact frozen forecasts and layout using `procedure_sha256`, `signoff_sha256` and `reaffirmation_sha256`. Use one signed file covering both reaffirmations. Publish and independently timestamp the complete package and forecast digest before testing. Retain all failures. Use separate campaigns for distinct process or operating conditions. Software can check matching bytes but cannot authenticate the people, laboratory, chronology or running chip.

## Replay eligible records

Use the complete sealed acquisition directories. A GitHub entrant's original probability is scored only if both copies resolve to the same strict direction on a given die and condition. A tie, overlapping brackets, inconsistent copies, unqualified control or censored boundary has no binary score. The action follows the public probability rule, switching to the graph only above 50%. Relative error and period regret are intervals. Keep all paired observations and the lot and die identities for uncertainty analysis. Repeated conditions are not independent dies.

```sh
python3 chip_score.py replay freeze.json runs/* --published "$PUBLISHED_SHA256" \
  --procedure procedure.pdf --signoff reviewed-release.pdf --reaffirmation predictions.pdf
python3 -m bench.study evaluate freeze.json runs/* --out paired.json
```

The first report uses entrant forecasts and the second compares extracted predictions. Neither updates a leaderboard or signs off a physical result.
