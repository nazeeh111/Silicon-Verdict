drc off
puts "PROCESS [tech name]"
if {[tech name] ne "ihp-sg13cmos5l"} {error "unexpected process"}
gds readonly true
gds rescale false
gds read input.gds
load $::env(SV_PARENT)
select top cell
extract style ngspice()
puts "VIEW [extract style]"
extract do capacitance
extract do coupling
extract all
ext2spice format ngspice
ext2spice cthresh 0
ext2spice scale off
ext2spice -o circuit.spice $::env(SV_PARENT)
puts "COMPLETE $::env(SV_PARENT)"
quit -noprompt
