# UG887 v1.6, U51, SW8, U44 and DS2/DS3. Signal directions are from the FPGA.
set_property -dict {PACKAGE_PIN H19 IOSTANDARD DIFF_SSTL15} [get_ports SYSCLK_P]
set_property -dict {PACKAGE_PIN G18 IOSTANDARD DIFF_SSTL15} [get_ports SYSCLK_N]
set_property -dict {PACKAGE_PIN AV40 IOSTANDARD LVCMOS18} [get_ports CPU_RESET]
set_property -dict {PACKAGE_PIN AU33 IOSTANDARD LVCMOS18} [get_ports UART_RX]
set_property -dict {PACKAGE_PIN AU36 IOSTANDARD LVCMOS18} [get_ports UART_TX]
set_property -dict {PACKAGE_PIN AM39 IOSTANDARD LVCMOS18} [get_ports FAULT]
set_property -dict {PACKAGE_PIN AN39 IOSTANDARD LVCMOS18} [get_ports ACCEPTED]
create_clock -name sys200 -period 5.000 [get_ports SYSCLK_P]
# No blanket false paths. Review asynchronous inputs and indication outputs separately.
