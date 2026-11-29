# Maintained entry point; retained filename for existing project assignments.
# 25 MHz only. External interface budgets are still incomplete.
set_time_format -unit ns -decimal_places 3
set resdmac_constraint_dir [file join [file dirname [info script]] constraints]
source [file join $resdmac_constraint_dir clocks.sdc]
source [file join $resdmac_constraint_dir legacy_exceptions.sdc]
