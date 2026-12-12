PYTHON ?= python3
.PHONY: audit test paper kits reproduce

audit:
	$(PYTHON) scripts/replay.py

test:
	$(PYTHON) scripts/replay.py --tests

paper:
	$(PYTHON) paper/figures.py --check
	$(PYTHON) paper/build.py --from-package --strict --render

kits:
	$(PYTHON) -m manufacturing.kit --out build/review
	$(PYTHON) -m manufacturing.probe --out build/review
	$(PYTHON) -m manufacturing.accumulator --out build/review

reproduce: test
	$(PYTHON) test/verify.py --full
	$(PYTHON) -m bench.rtl
	$(PYTHON) fpga/build.py
	$(PYTHON) fpga/probe.py --build
	$(PYTHON) fpga/accumulator.py --build
