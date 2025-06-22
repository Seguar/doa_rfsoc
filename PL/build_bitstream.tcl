# -------------------------------------------------------------------------------------------------
# Copyright (C) 2023 Advanced Micro Devices, Inc
# SPDX-License-Identifier: MIT
# ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- --

open_project build/vivado/doa_mts.xpr
set jobs [lindex $argv 0]
if {![string is integer -strict $jobs] || $jobs < 1} {
    error "Supply a positive number of Vivado jobs"
}
set synth [get_runs synth_1]
if {[get_property PROGRESS $synth] ne "100%"} {
    launch_runs synth_1 -jobs $jobs
    wait_on_run synth_1
    if {[get_property PROGRESS $synth] ne "100%"} {
        error "Synthesis failed. See [get_property DIRECTORY $synth]"
    }
}
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {
    launch_runs impl_1 -to_step write_bitstream -jobs $jobs
    wait_on_run impl_1
}
set run [get_runs impl_1]
if {[get_property PROGRESS $run] ne "100%" ||
    ![file isfile build/vivado/doa_mts.runs/impl_1/doa_mts_wrapper.bit]} {
    error "Implementation failed. See [get_property DIRECTORY $run]"
}
