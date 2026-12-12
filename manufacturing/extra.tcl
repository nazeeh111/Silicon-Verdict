# Same SDC, netlist and annotated interconnect as the completed macro.
read_liberty cells.lib
read_verilog chip.v
link_design tt_um_silicon_verdict
read_sdc chip.sdc
read_spef chip.spef
puts "REGISTER_CENSUS [llength [all_registers]]"
check_setup -verbose > setup.rpt
report_parasitic_annotation -report_unannotated > annotation.rpt
report_check_types -min_pulse_width -digits 6 -verbose > pulse.rpt
report_check_types -max_slew -max_capacitance -min_pulse_width -violators -digits 6 > limits.rpt
report_check_types -max_fanout -violators -digits 6 > fanout.rpt
foreach kind {max min} {
  report_checks -path_delay $kind -from [all_registers -clock_pins] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > reg_$kind.json
}
if {$::env(SV_PHASE) eq "yes"} {
  # Phase stimulus holds all controls high. Only ui_in[0] transitions.
  set_case_analysis 1 [get_ports {uio_in* ena rst_n}]
  foreach kind {max min} {
    report_checks -path_delay $kind -from [get_ports {ui_in[0]}] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > select_$kind.json
  }
} else {
  # A static broadcast launch has command 6 with bit 4 high. The input words
  # and enables are stable. The input and launch flops still receive clocks.
  set_case_analysis 1 [get_ports {ena rst_n uio_in[7] uio_in[6] uio_in[4]}]
  set_case_analysis 0 [get_ports {uio_in[5] uio_in[3] uio_in[2] uio_in[1] uio_in[0]}]
  foreach kind {max min} {
    report_checks -path_delay $kind -from [all_registers -clock_pins] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > held_$kind.json
  }
}
puts "REPORTS_COMPLETE"
