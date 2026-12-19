# Isolated register banks. Adapted from the paired SV4 comparison.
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
set n $::env(SV4_BITS)
set width $::env(SV4_WIDTH)
set height $::env(SV4_HEIGHT)
set extra $::env(SV4_CONTROL)
initialize_floorplan -site CoreSite -die_area [list 0 0 $width $height] \
    -core_area [list 4.8 3.78 [expr {$width-4.8}] [expr {$height-3.78}]]
foreach {layer step offset} {Metal1 0.42 0.0 Metal2 0.48 0.0 Metal3 0.42 0.0 Metal4 0.48 0.0 TopMetal1 3.28 1.64} {
  make_tracks $layer -x_offset $offset -x_pitch $step -y_offset $offset -y_pitch $step
}
set xin [expr {$mirror eq "left" ? 0.0 : $width}]
set xout [expr {$width-$xin}]
set first [expr {int(round($height / 0.42) - $n * 8) / 2}]
for {set i 0} {$i < $n} {incr i} {
  foreach {bus x offset} [list a $xin 0 b $xin 4 y $xout 2] {
    set y [expr {0.42*($first+8*$i+$offset)}]
    set pin [format {%s[%d]} $bus $i]
    place_pin -pin_name $pin -layer Metal3 -location [list $x $y] \
        -pin_size {1.2 0.24} -force_to_die_boundary
  }
}
if {$extra ne ""} {
  place_pin -pin_name $extra -layer Metal3 -location [list $xin [expr {$height-5.88}]] \
      -pin_size {1.2 0.24} -force_to_die_boundary
}
set mid [expr {$width/2.0}]
place_pin -pin_name clk -layer Metal2 -location [list $mid 0] -pin_size {0.24 1.2} -force_to_die_boundary
place_pin -pin_name rstn -layer Metal2 -location [list $mid $height] -pin_size {0.24 1.2} -force_to_die_boundary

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
    -sink_clustering_enable -sink_clustering_size 6 -sink_clustering_max_diameter 45 \
    -distance_between_buffers 38 -branching_point_buffers_distance 1 -dont_use_dummy_load
repair_clock_nets
detailed_placement
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_timing -hold -max_buffer_percent 100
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
