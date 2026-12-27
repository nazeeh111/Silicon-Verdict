# Preflight correction

The first [population commit](https://github.com/nazeeh111/Silicon-Verdict/commit/a39c6ff74a296bc84089d231d50c592de6f7b3e1) fixed the task list before any mapping. Its workflow and map driver contained an unresolved digest. All three initial jobs stopped at the checksum step, before simulation, mapping or timing. No batch generated a build artifact.

[First partition](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52044324187) · [Second](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52044342809) · [Third](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52044364772)

Read back the original `tasks.json` and compared it with the working tree. Its SHA-256 is `419191defafcf7fff4832ec6f74e39f85bd677418704b297765a0c970a5ab2b0`. Both checks now use that digest. An added test checks the driver and workflow against the same task bytes. The selection, workloads, source texts, training and decision rules are unchanged. The new runs evaluate the same inputs and the failed attempts supply no observations.
