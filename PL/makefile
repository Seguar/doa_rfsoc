# -------------------------------------------------------------------------------------------------
# Copyright (C) 2023 Advanced Micro Devices, Inc
# SPDX-License-Identifier: MIT
# ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- --

VIVADO ?= vivado
JOBS ?= 4
GHDL ?= ghdl
IVERILOG ?= iverilog
VVP ?= vvp
# The Vivado X_INTERFACE_INFO attributes are declared in the architectures.
GHDL_FLAGS = --std=08 -frelaxed-rules -Wno-specs
WINDOWS ?= 0 2 5
VHDL = src/cmpy_0.vhd src/iq_prod.vhd src/win_avg.vhd
RTL = $(VHDL) src/ADCRAMcapture.v src/DACRAMstreamer.v

.DELETE_ON_ERROR:
.PHONY: all block_design bitstream check_timing handoff test clean
all: handoff

block_design: build/vivado/doa_mts.xpr

build/vivado/doa_mts.xpr: build.tcl doa_mts.tcl $(RTL) xdc/doa_mts.xdc
	$(VIVADO) -mode batch -source build.tcl -notrace

bitstream: block_design
	$(VIVADO) -mode batch -source build_bitstream.tcl -notrace -tclargs $(JOBS)

check_timing: bitstream
	tclsh check_timing.tcl

handoff: check_timing
	$(VIVADO) -mode batch -source handoff.tcl -notrace

test:
	mkdir -p build/sim
	cd build/sim && $(GHDL) -a $(GHDL_FLAGS) $(addprefix ../../,$(VHDL)) ../../../tests/datapath_tb.vhd
	cd build/sim && $(GHDL) -e $(GHDL_FLAGS) datapath_tb
	cd build/sim && for k in $(WINDOWS); do \
		$(GHDL) -r $(GHDL_FLAGS) datapath_tb -gk=$$k --assert-level=error || exit 1; \
	done
	$(IVERILOG) -g2012 -Wall -s capture_tb -o build/sim/capture src/ADCRAMcapture.v ../tests/capture_tb.sv
	$(VVP) build/sim/capture

clean:
	rm -rf build/vivado build/overlay build/sim .Xil
