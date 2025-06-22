# Run from PL with Vivado 2022.2 and the RFSoC 4x2 board files installed.
if {![string match "2022.2*" [version -short]]} {
    error "The exported block design requires Vivado 2022.2"
}
set board realdigital.org:rfsoc4x2:part0:1.0
if {![llength [get_board_parts -quiet $board]]} {
    error "Install the board files for $board before creating the project"
}
create_project -force doa_mts build/vivado -part xczu48dr-ffvg1517-2-e
set_property board_part $board [current_project]
set_property target_language VHDL [current_project]

# The block design checks can_resolve_reference while being sourced. Add
# only the modules it uses, before loading it. IQ_product is an older design.
add_files -norecurse [list src/ADCRAMcapture.v src/DACRAMstreamer.v \
    src/cmpy_0.vhd src/iq_prod.vhd src/win_avg.vhd]
add_files -fileset constrs_1 -norecurse xdc/doa_mts.xdc
update_compile_order -fileset sources_1
set result [source doa_mts.tcl]
if {$result in {1 2 3} || ![llength [get_bd_cells -quiet /fifo_mat/win_avg_0]]} {
    error "Failed to recreate the hybrid doa_mts design"
}
set bd [get_files doa_mts.bd]
generate_target all $bd
set wrapper [make_wrapper -files $bd -top]
add_files -norecurse $wrapper
set_property top doa_mts_wrapper [current_fileset]
update_compile_order -fileset sources_1
