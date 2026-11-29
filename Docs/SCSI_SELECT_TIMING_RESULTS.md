# SCSI select/strobe ordering

2026-11-21. Follows [pulse-width/recovery validation](WD_PULSE_MARGIN_RESULTS.md).
The clock architecture remains 25 MHz SCLK with the existing PLL phases.

## Finding and correction

The previous sequencer changed DACK/CS and RE/WE on the same clock edge. A
digital simulation can accept that as zero setup/hold, but fitted clock and
output paths differ. The previous 10M04 fit had a negative DACK-before-WE
assertion estimate; DACK release relative to RE was negative on all variants.
For example, the previous 10M16 slow 85°C model gave -2.349 ns for DACK hold
after RE. These are conservative fitted-path bounds, not measured board faults.

The SCSI wrapper now stages external RE/WE on SCLK's falling edge, 10 ns after
the CLK90 sequencer-output edge. It retains DACK/CS for an additional CLK90
period through an OR with their delayed copies. This creates nominal 10 ns
assertion setup and 30 ns release hold; register-write CS already had an extra
cycle, so its nominal hold is 70 ns. The original RE/DACK signals still control
FIFO capture and the sequencer. Software peripheral reset retains its separate
top-level strobe override.

The select OR is intentional: each normal select pulse lasts multiple CLK90
periods, so the delayed copy is already high when the current copy falls.
Assertion propagates through the current register; release propagates through
the delayed register. The report script selects those operational paths
explicitly. This reasoning excludes reset transitions and does not authorize
a general false-path exception on either OR input.

No extra sequencer state or byte-cycle wait was added. DMA read/write pulse
widths remain 120/80 ns; register read/write widths remain 240/160 ns. The
ideal DMA byte-cycle ceilings from the previous step are unchanged. The 10 ns
shift reduces the internal read-data arrival allowance, which is why the
worst-case peripheral response and earliest-request tests must be rerun.

## Fitted results

Full builds with pinned Quartus 22.1std.2 succeed. Results are minima across
the three available operating corners for each device:

| Device | Select assertion margin | Select release margin | Minimum internal slack | Logic elements / registers |
|---|---:|---:|---:|---:|
| 10M02 | 7.258 ns | 30.375 ns | 0.152 ns | 878 / 511 |
| 10M04 | 7.037 ns | 29.920 ns | 0.144 ns | 1,632 / 914 |
| 10M16 | 7.048 ns | 29.804 ns | 0.145 ns | 1,627 / 918 |

The pulse-width diagnostic estimates also remain positive: DMA RE is at least
119.284 ns and register WE at least 159.310 ns across these fits. As before,
these estimates do not include external board/loading and clock-uncertainty
budgets. Positive internal slack does not establish overall timing closure.

`tools/check_scsi_order.py` adds the scenario's nominal edge separation to
earliest-minus-latest **arrival times**, including clock insertion. Using only
data-path delays would omit the different clock networks in this design.
The diagnostic max/min constraints normalize the launch edge, so the nominal
10/30/70 ns separations are restored explicitly by the checker. No external
I/O timing budget is inferred from the temporary 100/0 ns report bounds.

The required reserves are 5 ns for assertion and 20 ns for release. They are
project guard bands, not manufacturer specifications or measured board delays.
Actual external skew, clock uncertainty and desired remaining margin must fit
within the computed headroom before board sign-off. The checker rejects wrong
RTL/report profiles and absent reports; its CLI rejects the previous design's
negative margins and accepts all three new fits with these reserves.

## Tests and build gate

Final validation passes: **354/354 original DMA scenarios, 96/96 DMA timing
scenarios, 8/8 register timing scenarios, and all nine legacy pytest runners**.
The ordering monitor recorded 3,192 handshakes with minimum nominal setup of
10 ns and minimum hold of 30 ns. Register-write CS hold was 70 ns. Final
snapshot source hashes match the workspace RTL and Python tests.

`scsi_order.py` independently observes CS/DACK and RE/WE transitions at the
socket. It checks exactly one select per strobe, assertion setup, uninterrupted
selection during the strobe, release hold and completion counts. Measurements
are saved in each scenario's transaction JSON under `scsi_order`. This adds
ordering checks to the 96 DMA timing cases and eight register timing cases.
It does not relax the existing payload, transfer-count, FIFO-span or pulse checks.

An isolated copy with the previous output wiring fails the new register test
with `CS setup before WE: 0.0 ns`. The staged RTL passes the targeted tests,
including earliest legal DMA re-requests and delayed read data.

The build workflow now runs the fitted report/checker and saves its reports
with the firmware artifacts. The actual commands were validated locally for
all three devices; the GitHub workflow itself has not been run or published.

```text
quartus_sta -t ../tools/report_scsi_pins.tcl
python3 ../tools/check_scsi_order.py scsi_pin_reports --profile staged --assertion-reserve 5 --release-reserve 20
```

Final isolated builds: `sim_build/wd_order_builds/<device>/Quartus`.
Final regression snapshot: `sim_build/wd_order_validation`.
Logs: `sim_build/wd-order-*.log`. The negative-control log is
`sim_build/wd-order-negative.log`; fitted JSON summaries use
`sim_build/wd-order-summary-<device>.json`.

## Remaining closure work

1. Budget FPGA-to-WD-to-FPGA read-data paths, including the 70 ns DMA / 180 ns
   register access limits, earliest data release, and actual capture setup/hold.
2. Budget data arrival and release against WE at the WD pins, including data
   output enable and bus turnaround. Add board/adapter delay and loading.
3. Allocate measured or defensibly bounded external skew and clock uncertainty
   to the ordering reserves above; validate software reset separately.
4. Complete CPU/Ramsey input/output constraints and the CDC/reset audit.

This step establishes a repeatable FPGA-side ordering check, not full board
timing closure. The production design still has unconstrained external I/O.
