# Diagnostic input/data/OE paths. No production constraints are exported.
# Run from an already fitted RESDMAC Quartus project.
package require ::quartus::project
package require ::quartus::sta
project_open RESDMAC
create_timing_netlist
read_sdc
set data [get_ports {PD_PORT[*]}]
set rx [get_registers {*|SCSI_DATA__RX_LATCHED[*]}]
set fifo [get_registers {*|BUFFER[*]}]
set tx [get_registers {*|SCSI_DATA__TX_LATCHED[*]}]
set gates [get_registers {*|CPU2S_o *|F2S_o}]
foreach {name collection} [list data $data rx $rx fifo $fifo tx $tx gates $gates] {
    if {[get_collection_size $collection] == 0} {error "Missing $name collection"}
    post_message "$name collection: [get_collection_size $collection] nodes"
}
set_max_delay 100 -from $data -to $rx
set_min_delay 0 -from $data -to $rx
set_max_delay 100 -from $data -to $fifo
set_min_delay 0 -from $data -to $fifo
set_max_delay 100 -from $tx -to $data
set_min_delay 0 -from $tx -to $data
set_max_delay 100 -from $gates -to $data
set_min_delay 0 -from $gates -to $data
file mkdir scsi_data_reports
foreach_in_collection corner [get_available_operating_conditions] {
    set_operating_conditions $corner
    update_timing_netlist
    set label [get_operating_conditions_info -display_name $corner]
    regsub -all {[^a-zA-Z0-9]} $label _ label
    report_sdc -file "scsi_data_reports/${label}_sdc.txt"
    foreach {name source target} [list rx $data $rx fifo $data $fifo tx $tx $data gate $gates $data] {
        foreach kind {setup hold} {
            # All endpoints, enough paths for every FIFO bit. Includes the
            # output-enable paths in the gate group; inspect path type before
            # interpreting those as data arrival or bus release.
            set result [report_timing -from $source -to $target -$kind \
                -npaths 1024 -nworst 2 -detail full_path \
                -file "scsi_data_reports/${label}_${name}_${kind}.txt"]
            if {[lindex $result 0] == 0} {error "Missing $label $name $kind paths"}
        }
    }
}
delete_timing_netlist
project_close
