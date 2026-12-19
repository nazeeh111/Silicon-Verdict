# Why two compilers chose different gates

All 98 AIGs and all 294 Boolean proposals were frozen in [467367bb](https://github.com/nazeeh111/Silicon-Verdict/commit/467367bb045a2377dea0e55d6bba2041d537ecdc). The [first preparation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50522412910) failed without an artifact, and log access failed. Its exact cause is unknown. [22e37e3c](https://github.com/nazeeh111/Silicon-Verdict/commit/22e37e3c038de0cd875476040d17479c82414e62) added diagnostics and corrected module resolution for the later DEF reader. The [retry](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50523444284) stopped at regeneration, before acquiring FPGA or ASIC timing. See its [data archive](https://github.com/nazeeh111/Silicon-Verdict/tree/e1da4cf1dc7f55ed82801b4428bfab96c0ad9430).

On all 98 graphs the gate descriptions and ordered symbols matched after removing compiler comments. Only one of the 294 proposals differed. It was the zero-weight baseline for the low byte of 89a + 105b. Both outputs had 133 gates, cost 539 and 23 levels. All 65,536 inputs agreed. The new equation group for the same logical function changed a local factorization at signal 68. The released learned and quantized proposals matched in every case.

## Reproducible witness

At zero weights the learned exponential factor is one. The scale of a literal is the binary64 reciprocal of the fanout term. For a candidate of initial integer cost c, evaluate the ordered updates c ← c + uv for each cost u and scale v. One rounding at the end of each update gives a different comparison than rounding each product first.

| Cost at literal 68 | Fused | Separate |
| --- | --- | --- |
| 259 (NOR3) | 0x1.14bda12f684bep+4 | 0x1.14bda12f684bep+4 |
| 263 (AOI211) | 0x1.14bda12f684bep+4 | 0x1.14bda12f684bdp+4 |

The first option wins a tie. The second wins by one binary64 step in the separate evaluation. [The witness](witness.json) gives every participating operand and intermediate sum in hexadecimal. Exact fractions reproduce both orders. This is the only different initial choice in this example. Six original local refinement passes preserve a difference. The compiler intervention reproduces the full source hashes, including on the same Mac with contraction disabled and enabled. This establishes a sensitivity of the implementation to floating-point contraction. It does not establish an advantage or disadvantage of learning.

## Additional comparison declared before implementation results

Keep the exact 182 issued labels. Neither task selection nor scoring changes. Also prepare the one separate-rounding baseline as a diagnostic under the identical wrapper, Yosys, FPGA seeds and paired placement conditions. Report whether synthesis merges the two, whether periods change and whether the crossed comparison would change a conclusion. This additional run is outside all primary denominators. Both compilers must now recreate their respective archived outputs. The unmodified C++ implementation is compiled with explicit contraction flags. The x86 fused replay requires FMA support.

```sh
python3 -B -m benchmark.cutmap.contract
python3 -B -m benchmark.cutmap.contract --fetch
python3 -B -m benchmark.cutmap.contract --generate
python3 -B -m benchmark.cutmap.issue --reissue build/cutmap/check --front --both
```

The first command is offline. The second checks the failed job's raw archive. The last two also need the pinned library, compiler and NumPy in [issuance.md](../issuance.md). Only the final command needs the EDA tools.
