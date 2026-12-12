# Fresh single-library process per run. This is an experiment, never a device rating.
read_liberty cells.lib
read_verilog study.v
link_design $::env(SV_TOP)
if {$::env(SV_TOP) eq "tt_um_silicon_verdict"} {
read_sdc design.sdc
} else {
create_clock -name test_clock -period 20.0 [get_ports clk]
set_clock_uncertainty -setup 0.100 [get_clocks test_clock]
set_clock_uncertainty -hold 0.100 [get_clocks test_clock]
set io [get_ports {ui_in* uio_in* ena rst_n}]
set_input_transition 0.100 [all_inputs]
set_input_delay -clock test_clock -max 0.250 $io
set_input_delay -clock test_clock -min 0.100 $io
set_output_delay -clock test_clock -max 0.250 [all_outputs]
set_output_delay -clock test_clock -min -0.100 [all_outputs]
set_load 0.005 [all_outputs]
set_propagated_clock [get_clocks test_clock]
}
read_spef study.spef
puts "SV_REGISTERS [llength [all_registers]]"
check_setup -verbose > setup.rpt
report_parasitic_annotation -report_unannotated > annotation.rpt
report_check_types -min_pulse_width -digits 6 -verbose > pulse.rpt
report_check_types -max_slew -max_capacitance -min_pulse_width -violators -digits 6 > limits.rpt
report_clock_min_period
report_clock_skew -setup -digits 6
report_clock_skew -hold -digits 6
foreach kind {max min} {
  report_checks -path_delay $kind -from [all_registers -clock_pins] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > reg_$kind.json
  report_checks -path_delay $kind -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > all_$kind.json
}
puts "SV_REPORTS_COMPLETE"
