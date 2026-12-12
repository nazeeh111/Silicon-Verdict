# A separate external process-variation test

Source: Tim Strobel (2026), [Ring Oscillator Characterization under Supply Voltage and Body Bias Variation in 22nm FDSOI Technology](https://doi.org/10.18419/DARUS-5866), DaRUS V1, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [published file inventory](https://darus.uni-stuttgart.de/dataset.xhtml?persistentId=doi:10.18419/DARUS-5866) lists ten devices and measurements of frequency, jitter and supply current. This project has no affiliation with the authors. Any extracted tables are our transformations of the attributed source.

These are historical measurements of unrelated devices. They are ineligible for the benchmark, the physical learner or any claim about the IHP test chip. A held-out analysis of these records can examine how a ranking behaves across conditions. It cannot be a prospective physical experiment.

## Data availability check

First check the publicly catalogued identifiers and MD5 values, then inspect the record structure of only DUT 01. Record strong digests, field names, units, missing configurations, limits and repeated measurements before fixing the comparison. Keep all other files out of schema selection. If a file is inaccessible, malformed or materially incomplete, report it explicitly. The third file is shorter by catalogue size. Do not infer a complete rectangular design from equal metadata or silently replace missing observations.

Run `python3 external/darus/source.py` to inspect the first file. It needs curl and local storage for that single public data file. It requests no account or key. Data under `build/darus/` are local inputs. A comparison requires an additional, fixed analysis protocol.
