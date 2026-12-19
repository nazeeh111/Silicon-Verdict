# Start a separate process for each cell library and each netlist.
set here $::env(SV4_SCRIPT)
read_liberty $::env(SV4_LIB)
read_verilog $::env(SV4_NET)
link_design wrapper
source $here/design.sdc
if {$::env(SV4_STAGE) eq "extracted"} {
    set_propagated_clock [all_clocks]
    read_spef routed.spef
    report_parasitic_annotation -report_unannotated > annotation.rpt
}
puts "PORT_CENSUS registers [llength [all_registers]]"
check_setup -verbose > setup.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators -digits 8 > limits.rpt
foreach kind {max min} {
    report_checks -from [all_registers -clock_pins] -to [all_registers -data_pins] \
        -path_delay $kind -group_path_count 300 -endpoint_path_count 1 -format full_clock_expanded \
        -fields {slew cap fanout input net} -digits 8 > $kind.rpt
}
puts "PORT_COMPLETE $::env(SV4_STAGE)"
