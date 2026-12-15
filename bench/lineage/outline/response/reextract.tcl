# Use the actual routed wires in the input DEF. No design edit in this process.
set tech $::env(RCX_ROOT)
read_lef "$tech/lef/sg13cmos5l_tech.lef"
read_lef "$tech/lef/sg13cmos5l_stdcell.lef"
read_liberty "$tech/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
read_def layout.def
if {![design_is_routed]} { error "input is not routed" }
write_def exported.def
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_FILE)
write_spef output.spef
puts "SV_RCX_COMPLETE"
