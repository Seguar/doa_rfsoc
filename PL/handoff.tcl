# -------------------------------------------------------------------------------------------------
# Copyright (C) 2023 Advanced Micro Devices, Inc
# SPDX-License-Identifier: MIT
# ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- ---- --

open_project build/vivado/doa_mts.xpr
set bit build/vivado/doa_mts.runs/impl_1/doa_mts_wrapper.bit
set hwh build/vivado/doa_mts.gen/sources_1/bd/doa_mts/hw_handoff/doa_mts.hwh
foreach path [list $bit $hwh] {
    if {![file isfile $path] || ![file size $path]} {
        error "Missing build output $path"
    }
}
file mkdir build/overlay
write_hw_platform -fixed -include_bit -force -file build/overlay/doa_mts.xsa
validate_hw_platform build/overlay/doa_mts.xsa
file copy -force $bit build/overlay/doa_mts.bit
file copy -force $hwh build/overlay/doa_mts.hwh
