# Match the 25 MHz configuration in IP/Common/attpll.v.
create_clock -name SCLK -period 40.000 -waveform {0.000 20.000} [get_ports {SCLK}]
# Derive phase relationships from fitted PLL parameters, not hierarchy copies.
derive_pll_clocks

# The oscillator exists only in variants with the on-chip flash interface.
set resdmac_ufm_name {u_registers|u_registers_flash|flash_interface|onchip_flash|altera_onchip_flash_block|ufm_block|osc}
set resdmac_ufm_pins [get_pins -nowarn $resdmac_ufm_name]
if {[get_collection_size $resdmac_ufm_pins] > 0} {
    create_clock -name $resdmac_ufm_name -period 181.818 -waveform {0.000 90.909} $resdmac_ufm_pins
}
derive_clock_uncertainty
# No clock groups: SCLK and all PLL phases must remain related.
