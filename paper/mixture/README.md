# When can one repeated input reverse a layout decision?

[Six-page PDF](../../output/pdf/workload-boundaries.pdf) · [Standalone LaTeX](workload-boundaries-source.tar.gz) · [Set a workload](https://nazeeh111.github.io/Silicon-Verdict/repeats/) · [Published records](https://github.com/nazeeh111/Silicon-Verdict/tree/a1e8311d05a0552b3339334036bd9cf1e0534d71/manufacturing/toggles/mixture)

The note separates an original 20% prediction from a later proof of exact integer budgets. It uses isolated signed transitions on the same four extracted models as the [earlier study](../toggles/). No board or chip was run. The two placements do not estimate a distribution of future designs or processes.

The archive contains only `main.tex` and `values.tex`, including all five references. Extract it into an empty folder and run pdfLaTeX on `main.tex` three times. No shell escape or network access is needed with the packages installed. The anonymous manuscript leaves authorship and submission to the contributors.

## Check against the records

From the repository root use Python 3.12 or newer. The first command checks the source files, tables, inputs, reference set and PDF against the [publication manifest](publication.json). The second compiles directly from the archived files with TeX Live and Poppler.

~~~sh
python3 -B paper/paired_build.py mixture --check
python3 -B paper/paired_build.py mixture --from-package --texlive --render
~~~

The [table generator](numbers.py) reads the original and refined records separately and verifies all 30 rows against the published CSV, including exact cost fractions. To regenerate the underlying proofs, use the [two numerical readers](../../manufacturing/toggles/mixture/turnover.md#reproduction) and the [gate and extraction instructions](../../manufacturing/toggles/shift/inputs.md#replay).

The archived PDF was compiled twice from the two-file submission with Tectonic and a fixed source date, with identical output. All six pages of the second build were visually checked for clipping, tables, equations, references and running text. Its SHA-256 is `fa0736e05b640c2ed0e30fbb899c49685a889bb1f48944eae5fa44f145e53190`. Add `--exact` in place of `--texlive` to compare a matching Tectonic setup. A different font or TeX distribution can change bytes.

## References

We checked the floating-fill studies by [Yu, Zhang and Wang](https://doi.org/10.1109/TCAD.2005.853690) and [Kim, Petranovic and Sylvester](https://doi.org/10.1109/TVLSI.2009.2020392), the [Kron reduction paper](https://arxiv.org/abs/1102.2950), the [integer elimination paper](https://doi.org/10.1090/S0025-5718-1968-0226829-0) and [IHP's process status](https://github.com/IHP-GmbH/IHP-Open-PDK). None is evidence of independent validation of these layouts.
