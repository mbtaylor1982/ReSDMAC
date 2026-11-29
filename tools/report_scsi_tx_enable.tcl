# Check the new register-write TX enable under the production clock constraints.
# No diagnostic max/min delay overrides: these are real register-to-register paths.
package require ::quartus::project
package require ::quartus::sta
project_open RESDMAC
create_timing_netlist
read_sdc
set tx [get_registers {*|SCSI_DATA__TX_LATCHED[*]}]
if {[get_collection_size $tx] != 8} {error "Expected eight SCSI TX registers"}
file mkdir scsi_tx_enable_reports
foreach_in_collection corner [get_available_operating_conditions] {
    set_operating_conditions $corner
    update_timing_netlist
    set label [get_operating_conditions_info -display_name $corner]
    regsub -all {[^a-zA-Z0-9]} $label _ label
    foreach name {WE_o CPU2S_o} {
        set source [get_registers "*|$name"]
        if {[get_collection_size $source] != 1} {error "Expected one $name register"}
        foreach kind {setup hold} {
            set result [report_timing -from $source -to $tx -$kind \
                -npaths 64 -nworst 1 -detail full_path \
                -file "scsi_tx_enable_reports/${label}_${name}_${kind}.txt"]
            if {[lindex $result 0] != 8} {error "Expected all eight $label $name $kind paths: $result"}
            if {[lindex $result 1] < 0} {error "Negative $label $name $kind slack: $result"}
        }
    }
}
delete_timing_netlist
project_close
