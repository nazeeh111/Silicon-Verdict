# A fixed comparison fixture. Its only outputs are engineering data.
set here $::env(SV4_SCRIPT)
set pdk $::env(SV4_PDK)
set mirror $::env(SV4_MIRROR)
if {$mirror ne "left" && $mirror ne "right"} { error "pin side" }
read_lef "$pdk/lef/sg13cmos5l_tech.lef"
read_lef "$pdk/lef/sg13cmos5l_stdcell.lef"
read_liberty "$pdk/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
read_verilog ../net.v
link_design wrapper
source $here/design.sdc
initialize_floorplan -site CoreSite -die_area {0 0 153.60 151.20} -core_area {4.80 3.78 148.80 147.42}
foreach {layer step offset} {Metal1 0.42 0.0 Metal2 0.48 0.0 Metal3 0.42 0.0 Metal4 0.48 0.0 TopMetal1 3.28 1.64} {
  make_tracks $layer -x_offset $offset -x_pitch $step -y_offset $offset -y_pitch $step
}
set xin [expr {$mirror eq "left" ? 0.0 : 153.6}]
set xout [expr {153.6-$xin}]
set bytes $::env(SV4_BYTES)
if {$bytes ni {3 4 5 6}} { error "wrong input count" }
for {set i 0} {$i < 8*$bytes} {incr i} {
  set y [expr {13.44+2.52*$i}]
  set bit [expr {8*($i % $bytes)+$i/$bytes}]
  place_pin -pin_name [format {x[%d]} $bit] -layer Metal3 -location [list $xin $y] \
      -pin_size {1.2 0.24} -force_to_die_boundary
}
for {set i 0} {$i < 10} {incr i} {
  set y [expr {10.08+14.28*$i}]
  place_pin -pin_name [format {y[%d]} $i] -layer Metal3 -location [list $xout $y] \
      -pin_size {1.2 0.24} -force_to_die_boundary
}
place_pin -pin_name clk -layer Metal2 -location {76.80 0} -pin_size {0.24 1.2} -force_to_die_boundary
place_pin -pin_name rstn -layer Metal2 -location {76.80 151.20} -pin_size {0.24 1.2} -force_to_die_boundary

add_global_connection -net VDD -inst_pattern {.*} -pin_pattern {^VDD$} -power
add_global_connection -net VSS -inst_pattern {.*} -pin_pattern {^VSS$} -ground
global_connect
set_voltage_domain -power VDD -ground VSS
define_pdn_grid -name coregrid -pins {TopMetal1}
add_pdn_stripe -grid coregrid -layer Metal1 -width 0.44 -followpins
add_pdn_stripe -grid coregrid -layer Metal4 -width 1.0 -pitch 50.0 -offset 10.0 -spacing 2.0
add_pdn_stripe -grid coregrid -layer TopMetal1 -width 2.0 -pitch 50.0 -offset 10.0 -spacing 4.0
add_pdn_connect -grid coregrid -layers {Metal1 Metal4}
add_pdn_connect -grid coregrid -layers {Metal4 TopMetal1}
pdngen

set_routing_layers -signal Metal2-Metal4 -clock Metal2-Metal4
set_wire_rc -signal -layer Metal2
set_wire_rc -clock -layer Metal3
global_placement -density 0.60 -routability_driven
estimate_parasitics -placement
repair_design
detailed_placement
repair_clock_inverters
clock_tree_synthesis -root_buf sg13cmos5l_buf_16 \
    -buf_list {sg13cmos5l_buf_8 sg13cmos5l_buf_4 sg13cmos5l_buf_2} \
    -sink_clustering_enable -sink_clustering_max_diameter 45
repair_clock_nets
detailed_placement
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_timing -hold
detailed_placement
global_connect
check_placement -verbose
global_route -congestion_iterations 70
detailed_route -output_drc violations.rpt -verbose 0
if {![design_is_routed]} { error "incomplete routing" }
puts "PORT_CENSUS drc [detailed_route_num_drvs]"
check_antennas
puts "PORT_CENSUS antenna [ant::antenna_violation_count]"
write_def routed.def
write_verilog routed.v
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(SV4_RCX)
write_spef routed.spef
puts "PORT_COMPLETE $mirror"
