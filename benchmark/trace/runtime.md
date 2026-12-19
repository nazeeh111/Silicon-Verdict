# One interrupted floorplan

The [24-bit addition run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50526721136) had 10 source implementations. All ten FPGA and 19 of the 20 ASIC jobs returned reports. OpenROAD timed out at 600 s on the right-hand skip8 layout. Its [archived log](https://github.com/nazeeh111/Silicon-Verdict/tree/5403d4e409b7775a65dface8f6f1e793a30a3f69) ends with the detailed router's global-routing pin query initialization. The last log message does not identify the cause of the timeout.

Increase only the wall-clock allowance for this experiment's OpenROAD process from 600 to 2700 seconds. Keep the image, arguments, thread count, environment settings, layout script and scoring constant. Rerun the entire 24-bit task. Check every earlier returned observation for equality and retain the incomplete evidence. Prospective routing will have the same longer process allowance. Repair and resource use remain part of the reported products.

The router also reports unsupported LEF58 enclosure syntax on several vias. Its marker count is a tool diagnostic. A clean comparison block has no independent foundry or shuttle design-rule clearance.
