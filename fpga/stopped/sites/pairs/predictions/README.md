# Two different freezes

The [three transfer predictions](https://github.com/nazeeh111/Silicon-Verdict/commit/9f874d5b647a30cac3703ef157759d6b411a6636) preceded any pair simulation or scoring. The [clocked harness](https://github.com/nazeeh111/Silicon-Verdict/commit/59823a40b9509561e80a6d981d71e3693f6b54b4) ran separately from the [Boolean interpreter](https://github.com/nazeeh111/Silicon-Verdict/commit/05090ff9ff140f6310a08fecc49acd576e7e8912). This folder holds the interpreter's output digests. Both local simulations were already running when these digests became available. We had checked the first 43 cases of each against the earlier controls. The post-launch digests provide a discrepancy check with a second implementation of the same model. They are not a second blinded forecast.

For each image the file lists the concatenation digest and the SHA-256 digest per case. Order is healthy, 41 singles, one isolated control, then unordered pairs of shared outputs in lexicographic order with one-based site numbers. Each block contains 65,536 consecutive samples ordered by A + 256 Q. Each sample contains addresses 6 through 13 in order, then 0 and 5. Predictions cover simulated logic only. They contain no fabricated-device or board observations.

Run from the repository root. The second command repeats both Boolean evaluations. The third needs the completed simulator recordings.

```sh
python3 -B -m fpga.stopped.sites.pairs.expected
python3 -Bu -m fpga.stopped.sites.pairs.expected --repeat
python3 -Bu -m fpga.stopped.sites.pairs.expected --observed
```
