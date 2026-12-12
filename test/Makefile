# Standalone self-checker, including the TT gl_test flow.
PDK ?= ihp-sg13cmos5l
CELL := $(patsubst ihp-%,%,$(PDK))
LIB := $(PDK_ROOT)/$(PDK)/libs.ref/$(CELL)_stdcell/verilog
ifeq ($(GATES),yes)
SOURCES = -DGL_TEST -DFUNCTIONAL -DSIM $(wildcard $(LIB)/$(CELL)_udp.v) $(LIB)/$(CELL)_stdcell.v gate_level_netlist.v
else
SOURCES = ../src/project.v
endif

.PHONY: all clean
all:
	python3 xunit.py $(SOURCES)
clean:
	python3 -c "from pathlib import Path; [Path(p).unlink(missing_ok=True) for p in ('tb.vvp', 'results.xml')]"
