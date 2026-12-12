#!/bin/sh
set -eu
python3 asic/stage_counter.py
yosys -p 'read_verilog -sv asic/johnson.v test/johnson.v; prep -top sv_edge_invariant -flatten; sat -verify -prove mismatch 0 -show count,rst_n,ena,arbitrary' > build/counter/proof.log
grep 'SAT proof finished - no model found: SUCCESS' build/counter/proof.log
iverilog -g2012 -s tb -o build/counter/verify.vvp build/counter/src/project.v build/counter/test/tb.sv
vvp build/counter/verify.vvp +n=256 > build/counter/direct.log
grep 'EDGE PASS cycles=512 added=1537' build/counter/direct.log
grep 'PASS trials=276 checks=16717' build/counter/direct.log
