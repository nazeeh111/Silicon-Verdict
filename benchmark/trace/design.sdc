# Nominal setup and hold margins in ns. This is an isolated comparison block.
create_clock -name core -period 20.0 [get_ports clk]
set_clock_uncertainty -setup 0.100 [get_clocks core]
set_clock_uncertainty -hold 0.030 [get_clocks core]
set_input_transition 0.100 [all_inputs]
set ports [list a* b*]
if {$::env(SV4_CONTROL) ne ""} { lappend ports $::env(SV4_CONTROL) }
set active_data [get_ports $ports]
set_input_delay -clock core -max 0.250 $active_data
set_input_delay -clock core -min 0.100 $active_data
set_output_delay -clock core -max 0.250 [all_outputs]
set_output_delay -clock core -min -0.100 [all_outputs]
set_load 0.006 [all_outputs]
set_case_analysis 1 [get_ports rstn]
set_false_path -from [get_ports rstn]
