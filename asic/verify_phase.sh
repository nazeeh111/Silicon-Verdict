#!/bin/sh
set -eu
python3 asic/phase.py
verilator --lint-only --top-module tt_um_silicon_verdict build/phase/project.v
iverilog -g2012 -s tb -o build/phase/direct.vvp build/phase/project.v test/tb.sv
vvp build/phase/direct.vvp +n=256 > build/phase/direct.log
grep 'PASS trials=276 checks=15180' build/phase/direct.log
cd build/phase
sed 's|../../src/project.v|project.v|' ../../asic/map.ys > phase.ys
yosys -s phase.ys > map.log
grep 'Chip area for module' map.log
yosys -p 'read_verilog project.v ../../test/phase.v; prep -top phase_proof -flatten; memory_map; opt; sat -verify -seq 9 -prove-skip 8 -prove mismatch 0 -show t,code,data,addr' > proof.log
grep 'SAT proof finished - no model found: SUCCESS' proof.log
