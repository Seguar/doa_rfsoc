# -------------------------------------------------------------------------------------------------
# Copyright (C) 2023 Advanced Micro Devices, Inc
# SPDX-License-Identifier: MIT
# ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- --

set report build/vivado/doa_mts.runs/impl_1/doa_mts_wrapper_timing_summary_routed.rpt
set fd [open $report r]
set timing_met 0
while {[gets $fd line] >= 0} {
    if {[string trim $line] eq "All user specified timing constraints are met."} {
        set timing_met 1
        break
    }
}
close $fd
if {!$timing_met} {
    error "Timing check failed. Inspect $report before using this build"
}
puts "Timing constraints are met."
