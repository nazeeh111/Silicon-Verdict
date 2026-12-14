# Vivado non-project report build only. No hardware project, image or cable.
if {$argc != 2} {error "Expected a build directory and either legacy or dsp"}
lassign $argv trial panel
if {![regexp {^[0-9A-Za-z_-]+$} $trial] || $panel ni {legacy dsp}} {
    error "Unknown rehearsal"
}
set stage [file join build $trial $panel]
set out [file join $stage vivado]
if {![file isfile [file join $stage receipt.json]] || [file exists $out]} {
    error "Complete the digital rehearsal first and use a new build directory"
}
file mkdir $out
set sources [list [file join $stage design.v] fpga/uart.v fpga/snapshot.v fpga/vc709/top.v]
foreach path $sources {read_verilog $path}
read_xdc fpga/vc709/board.xdc
synth_design -top sv_vc709 -part xc7vx690tffg1761-2 -max_dsp 0
set_property CFGBVS GND [current_design]
set_property CONFIG_VOLTAGE 1.8 [current_design]
set stages [get_cells -hierarchical -filter {ASYNC_REG == TRUE}]
if {[llength $stages] < 8} {error "Review button, lock and RX synchronizer retention"}
opt_design
place_design
route_design
report_io -file [file join $out io.rpt]
report_utilization -file [file join $out utilization.rpt]
report_route_status -file [file join $out route.rpt]
report_timing_summary -delay_type min_max -report_unconstrained -file [file join $out timing.rpt]
report_cdc -details -file [file join $out cdc.rpt]
report_clocks -file [file join $out clocks.rpt]
report_methodology -file [file join $out methodology.rpt]
report_drc -file [file join $out drc.rpt]
write_checkpoint [file join $out placed.dcp]
set mmcm [get_cells -hierarchical -filter {REF_NAME == MMCME2_ADV || REF_NAME == MMCME2_BASE}]
if {[llength $mmcm] != 1} {error "Expected exactly one MMCM"}
set root [get_clocks -of_objects [get_pins -of_objects $mmcm -filter {REF_PIN_NAME == CLKOUT0}]]
if {[llength $root] != 1 || abs([get_property PERIOD $root]-83.333333) > 0.002} {
    error "Unexpected output clock"
}
foreach kind {min max} {
    set path [get_timing_paths -delay_type $kind -max_paths 1]
    if {[llength $path] != 1 || [get_property SLACK $path] < 0} {
        error "Unmet or unknown internal timing"
    }
}
if {[llength [get_drc_violations -filter {SEVERITY == Error || SEVERITY == "Critical Warning"}]]} {
    error "Unresolved DRC findings"
}
puts "Review all reports and the exact board revision. No device access or programming."
