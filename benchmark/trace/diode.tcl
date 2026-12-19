# Insert into the canonical flow immediately after the first detailed route.
write_def initial.def
write_verilog initial.v
check_antennas -report_file initial.rpt
set flagged [ant::antenna_violation_count]
puts "ANT_BEFORE $flagged"
if {$flagged == 0} {error "expected original violation"}
set passes 0
while {$flagged > 0 && $passes < 3} {
    incr passes
    repair_antennas
    global_connect
    check_placement -verbose
    detailed_route -output_drc violations.rpt -verbose 0
    check_antennas -report_file "repair-$passes.rpt"
    set flagged [ant::antenna_violation_count]
    puts "ANT_PASS $passes $flagged"
}
puts "ANT_ROUNDS $passes"
