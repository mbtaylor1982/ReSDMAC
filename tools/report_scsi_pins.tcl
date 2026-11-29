# Run with quartus_sta -t /path/to/tools/report_scsi_pins.tcl from a fitted
# Quartus project directory. Diagnostic constraints exist only in this process.
# These reports are NOT interface timing sign-off or production SDC budgets.
package require ::quartus::project
package require ::quartus::sta
project_open RESDMAC
create_timing_netlist
read_sdc

set pins [get_ports {_IOR _IOW _CSS _DACK}]
if {[get_collection_size $pins] != 4} {
    error "Expected all four SCSI control ports"
}
# Artificial bounds expose otherwise unconstrained register-to-pin paths.
# Restrict launch registers to the operational sequencer outputs (exclude the
# separate peripheral-reset path). No settings are exported to the project.
set staged [expr {[get_collection_size [get_registers -nowarn {*|RE_pin}]] > 0}]
if {$staged} {
    set launches [get_registers {*|RE_pin *|WE_pin *|SCSI_CS_o *|DACK_o *|SCSI_CS_hold *|DACK_hold}]
    set expected 6
} else {
    set launches [get_registers {*|RE_o *|WE_o *|SCSI_CS_o *|DACK_o}]
    set expected 4
}
if {[get_collection_size $launches] != $expected} {
    error "Unexpected SCSI output register collection"
}
set_max_delay 100 -from $launches -to $pins
set_min_delay 0 -from $launches -to $pins
file mkdir scsi_pin_reports
foreach_in_collection corner [get_available_operating_conditions] {
    set_operating_conditions $corner
    update_timing_netlist
    set label [get_operating_conditions_info -display_name $corner]
    regsub -all {[^a-zA-Z0-9]} $label _ label
    foreach pin {_IOR _IOW _CSS _DACK} {
        foreach edge {rise fall} {
            set source $launches
            if {$staged} {
                # Active select pulses last multiple CLK90 periods. Their OR
                # output falls via the current register, rises via the hold
                # register. Other OR-input transitions are masked by its mate.
                switch $pin {
                    _IOR {set source [get_registers {*|RE_pin}]}
                    _IOW {set source [get_registers {*|WE_pin}]}
                    _CSS {
                        if {$edge eq "rise"} {set source [get_registers {*|SCSI_CS_hold}]} \
                        else {set source [get_registers {*|SCSI_CS_o}]}
                    }
                    _DACK {
                        if {$edge eq "rise"} {set source [get_registers {*|DACK_hold}]} \
                        else {set source [get_registers {*|DACK_o}]}
                    }
                }
            }
            foreach kind {setup hold} {
                set result [report_timing -from $source -${edge}_to [get_ports $pin] \
                    -$kind -npaths 1 -detail full_path \
                    -file "scsi_pin_reports/${label}_${pin}_${edge}_${kind}.txt"]
                if {[lindex $result 0] != 1} {
                    error "Missing $label $pin $edge $kind path"
                }
            }
        }
    }
}
delete_timing_netlist
project_close
