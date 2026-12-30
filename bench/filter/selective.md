# The selective queue has stopped

[Committed before this family was mapped](https://github.com/nazeeh111/Silicon-Verdict/commit/cf705fe26b774f8340cc139ce3795178888da776) · [All six stopping decisions](stops.json) · [Only the requested route reports](selective.json.z)

At this snapshot **36 nextpnr jobs have run and 36 remain unrequested**. The job directory and log agreed with the requested set. In each of the six symmetric filters the selected design has three reported periods. Each rival has one. Under the three-seed finite-maximum objective, every selected design is within 2.01% of the unknown optimum regardless of the values of the deferred cells. These are conditional statements on FPGA timing estimates. The complete outcomes will be checked separately after this snapshot. No measured frequency, manufacturing result, energy or wall-time improvement follows.

## Independently replay before any audit

~~~sh
python3 -B bench/filter/selected.py
python3 -B bench/filter/test_live.py -v
python3 -B bench/filter/smooth.py --reference
~~~

The first command needs only the published first-stage files and Python 3.12+. It does not import the scheduler or read any deferred reports. It reconstructs the task hash order, prices and critical-path totals. Before each request it checks the next priority, enumerates the best-case remaining effort, checks the worst-case effort and rejects an early or late stop. It tests each deletion from each final certificate. Each of the **36** deletions invalidated its respective choice. The third command uses a C99 compiler. It compares every assignment of all 24 mapped designs with a directly enumerated arithmetic reference and checks register transitions. The bit-sliced verifier and direct C enumerator agree.

A first pass over the logic failed. Four mappings tied a high capture bit to zero where the function cannot reach it. Our original verifier counted that constant as a register. No routing had started. The repaired check requires the constant to agree with the pre-capture net, checks its value across all 1,048,576 assignments and accounts for it in parity. The regression replaces either or both constants by one and requires failure. We retained every design and replayed all 88 original mappings before starting the queue.

To reproduce the selective execution in an empty workspace with the [same tools](README.md), run `python3 -B bench/filter/smooth.py --map` followed by `python3 -B bench/filter/live.py --execute`. The original recorded map includes an environment-dependent source digest, and duration values vary. Reproducing tool outputs at another location is distinct from replaying the committed certificates. The published files are write-once. Run in an isolated copy with fresh output paths for a new cohort. Selective execution is sequential. Do not put completed audit results in the same input workspace before selection. No program here operates a board.
