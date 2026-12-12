# Practice graph to GDS

These two project-authored graphs exercise a different function pair. They are not public entries. Their periods and probabilities are illustrative. The [roster](roster/roster.json) comes from [the generator revision](https://github.com/nazeeh111/Silicon-Verdict/commit/6ae2cb499865365baaec0fc3ea4990bb7181ec32). Each task has just one eligible practice graph, so a fixed example beacon cannot select between alternative entrants.

The two-tile experiment fixes unsigned-byte subtraction and `(5A + 7B) mod 256`. Each has Direct, a conventional implementation chosen from three disclosed FPGA estimates, and a graph. Each design is instantiated twice. The graph for subtraction computes XOR minus twice the borrow mask. The second adds A − B to 4A + 8B. Use AREA 0 on the same IHP SG13CMOS5L target as the earlier study. Keep any placement, timing, test or verification failures. Do not rank the illustrative forecasts.

Regenerate the [locked vehicle](vehicle.json) in a clean checkout. Check the wrapper, generated arithmetic, host, and actual firmware pin sequence before layout.

```sh
bash benchmark/rehearsal/stage.sh
cd build/practice-ihp
python3 test/verify.py --full
make -C test
python3 -m bench.rtl
python3 -m bench rehearse build/virtual
```

The manual [physical design workflow](../../.github/workflows/round-chip.yml) uses only these fixed rehearsal bytes. It will not run untrusted HDL from a pull request. Check original source, process, parasitics, DRC, macro-level LVS, gate test, timing endpoints and all state bits after layout. Preserve the official archive separately from the re-created sources. This is an engineering test of the contest pipeline. A project-built sample has no standing and cannot generate device data.
