# Run ONLY in a disposable copy of a fitted Quartus project. This diagnostic
# writes OUTPUT_PIN_LOAD assignments and reruns delay annotation in that copy.
# Required environment: RESDMAC_ISOLATED_PROBE=1, SCSI_LOAD_PF=<integer>.
# For verified advanced-I/O loading: SCSI_ADVANCED_IO=ON, SCSI_BOARD_MODEL=1.
# SCSI_FULL_REPORTS=1 also regenerates the pin/data reports in this copy.
# An accepted assignment is not proof that the timing model used the load.
package require ::quartus::project
package require ::quartus::sta
if {![info exists ::env(RESDMAC_ISOLATED_PROBE)] || $::env(RESDMAC_ISOLATED_PROBE) ne "1"} {
    error "Use a disposable fitted project copy and set RESDMAC_ISOLATED_PROBE=1"
}
if {![info exists ::env(SCSI_LOAD_PF)]} {error "SCSI_LOAD_PF is required"}
set load $::env(SCSI_LOAD_PF)
if {![string is integer -strict $load] || $load < 0 || $load > 10000} {
    error "SCSI_LOAD_PF must be an integer from 0 to 10000"
}
project_open RESDMAC
if {[info exists ::env(SCSI_ADVANCED_IO)]} {
    if {$::env(SCSI_ADVANCED_IO) ni {ON OFF}} {error "SCSI_ADVANCED_IO must be ON or OFF"}
    set_global_assignment -name ENABLE_ADVANCED_IO_TIMING $::env(SCSI_ADVANCED_IO)
}
post_message "Advanced I/O setting: [get_global_assignment -name ENABLE_ADVANCED_IO_TIMING]"
set ports {_IOR _IOW _DACK _CSS}
# OUTPUT_PIN_LOAD does not support wildcard pin assignments.
for {set i 0} {$i < 16} {incr i} {lappend ports [format {PD_PORT[%d]} $i]}
foreach port $ports {
    set_instance_assignment -name OUTPUT_PIN_LOAD $load -to $port
    if {[info exists ::env(SCSI_BOARD_MODEL)] && $::env(SCSI_BOARD_MODEL) eq "1"} {
        set_instance_assignment -name BOARD_MODEL_FAR_C "${load}P" -to $port
    }
}
export_assignments
create_timing_netlist -force_dat
read_sdc
set source [get_registers {*|RE_pin}]
set target [get_ports _IOR]
if {[get_collection_size $source] != 1 || [get_collection_size $target] != 1} {
    error "Expected exactly one staged read register and read-strobe pin"
}
set_max_delay 100 -from $source -to $target
set_min_delay 0 -from $source -to $target
set output "scsi_environment_load_${load}pF"
file mkdir $output
foreach_in_collection corner [get_available_operating_conditions] {
    set_operating_conditions $corner
    update_timing_netlist
    set label [get_operating_conditions_info -display_name $corner]
    regsub -all {[^a-zA-Z0-9]} $label _ label
    report_timing -from $source -fall_to $target -setup -npaths 1 -detail full_path \
        -file "$output/${label}_ior.txt"
    report_datasheet -file "$output/${label}_datasheet.txt"
    report_sdc -file "$output/${label}_sdc.txt"
}
delete_timing_netlist
project_close
if {[info exists ::env(SCSI_FULL_REPORTS)] && $::env(SCSI_FULL_REPORTS) eq "1"} {
    if {![info exists ::env(SCSI_BOARD_MODEL)] || $::env(SCSI_BOARD_MODEL) ne "1" ||
        ![info exists ::env(SCSI_ADVANCED_IO)] || $::env(SCSI_ADVANCED_IO) ne "ON"} {
        error "Full loaded reports require SCSI_BOARD_MODEL=1 and SCSI_ADVANCED_IO=ON"
    }
    source [file join [file dirname [info script]] report_scsi_pins.tcl]
    source [file join [file dirname [info script]] report_scsi_data.tcl]
    foreach dir {scsi_pin_reports scsi_data_reports} {
        set handle [open "$dir/load_model.json" w]
        puts $handle "\{\"schema_version\":1,\"load_pf\":$load,\"model\":\"advanced_io_lumped_capacitance\"\}"
        close $handle
    }
}
