# External arithmetic designs

The published benchmark uses the following source data, fetched if requested. The repository retains hashes and derived test and synthesis records.

* [ArithsGen](https://github.com/ehw-fit/ariths-gen/tree/2b5cc8f783b778043fdfca3d3f7e50a35cb69eaf) by Jan Klhůfek, Vojtěch Mrázek and contributors. The [package metadata](https://github.com/ehw-fit/ariths-gen/blob/2b5cc8f783b778043fdfca3d3f7e50a35cb69eaf/setup.cfg) identifies MIT. The original generated circuits are obtained from the authors' Git tree. See [ArithsGen, DDECS 2022, pp. 44–47](https://doi.org/10.1109/DDECS54261.2022.9770152).
* [LogikBench](https://github.com/zeroasiccorp/logikbench/blob/58539b81d9c622a6b55a4cabde5d6b1288b9fe1e/logikbench/benchmarks/arithmetic/mul/rtl/mul.v), multiplication operator by Andreas Olofsson, Zero ASIC Corporation. Both direct and Booth adapt this parameterized module to two eight-bit inputs. Its [MIT license](https://github.com/zeroasiccorp/logikbench/blob/58539b81d9c622a6b55a4cabde5d6b1288b9fe1e/LICENSE) follows.

The [input index](inputs.json) records exact repositories, revisions, file paths, Git blobs, lengths and digests. This project adds a shared interface, independently synthesized netlists, fixtures, simulations, timing reports and analysis.

The MIT License (MIT)

Copyright (c) 2025 Zero ASIC Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
