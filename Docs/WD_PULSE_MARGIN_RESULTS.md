# WD pulse-width and recovery correction

2026-11-21. Follows [the register-read correction](WD_REGISTER_TIMING_FIX.md).

Follow-up: [select/strobe ordering](SCSI_SELECT_TIMING_RESULTS.md) adds staged
socket outputs and fitted assertion/release checks without further byte-cycle
wait states. The pulse-width work in this report remains the baseline.

## RTL behavior

At the supported 25 MHz clock:

| Operation | Previous nominal pulse | New nominal pulse | WD33C93A minimum |
|---|---:|---:|---:|
| DMA read RE | 80 ns | 120 ns | 80 ns |
| Register write WE | 120 ns | 160 ns | 120 ns |
| DMA write WE | 80 ns | 80 ns | 50 ns |
| Register read RE | 240 ns | 240 ns | 180 ns |

`SCSI_SM_INTERNALS.v` keeps RE and DACK active through `S2F_2`. At the final
FIFO capture edge the old byte/write pointers still select the current byte;
the registered pointer-increment controls take effect afterwards. FIFO count
and partial-word handling are unchanged.

Pulse extension alone shortened the earliest possible read-strobe inactive
interval below the WD's 100 ns minimum. A new `S2F_5` recovery state restores
at least three clocks (120 ns) between DMA read strobes. It leaves transfer
controls inactive and performs no additional pointer/count update. The minimum
read-handshake period becomes six clocks (240 ns), before memory/arbitration
stalls. This is a deliberate timing/throughput tradeoff, not a measured transfer
rate on hardware.

For SCSI-to-RAM DMA, the ideal sequencer ceiling therefore changes from one
byte per 200 ns (5.0 MB/s) to one per 240 ns (about 4.17 MB/s), a 16.7% reduction
in that ceiling. Actual disk-read throughput need not fall by that percentage:
the drive, negotiated SCSI transfer rate, memory stalls and arbitration can
already be limiting. RAM-to-SCSI DMA gains no additional per-byte cycles from
this change. The added 40 ns register-access waits apply to control operations,
not every DMA byte. Hardware benchmarks are needed to quantify net throughput.

Register writes hold WE through `C2S_3`, and acknowledge in `C2S_4` with data
and chip select retained through WE release. CPU software sees one additional
wait clock. Register addresses, software-visible control bits, transfer data,
flush and STOP semantics are preserved; no driver modification is required.

## Verification changes and negative controls

The tests retain the manufacturer's timing minima and add a **20 ns nominal
engineering reserve** for the two extended pulses. That reserve is a regression
guard, not a measured or complete board-delay budget. Both assertions fail on
the previous RTL, with 80 ns DMA RE and 120 ns register WE.

The DMA timing matrix now covers relaxed requests and the earliest legal next
request. The latter waits at least 30 ns after DACK release and 100 ns after DRQ
went inactive, with the existing phase offsets applied. Data access and request
release remain independent. This doubles the WD DMA matrix from 48 to 96
scenarios, while preserving the original 354 DMA cases and eight register cases.

An intermediate pulse-only change failed the earliest-request test with
`WD inactive strobe interval below 100 ns`. The final recovery-state change
passes that reproduction. No timing limit was weakened to accommodate the RTL.

Evidence logs:

- `sim_build/wd-pulse-before.log`: nominal reserve failures on previous RTL.
- `sim_build/wd-pulse-recovery-before.log`: recovery failure with pulse extension only.
- `sim_build/wd-pulse-recovery-fixed.log`: targeted recovery reproduction passes.

## Reproducible final validation

Final results: **354/354 original DMA scenarios, 96/96 WD DMA timing scenarios,
8/8 WD register timing scenarios, and all nine legacy pytest runners pass**.
The final timing matrix covers 3,168 byte handshakes. Measured DMA RE is 120 ns;
the minimum read-strobe inactive interval is 120 ns, including earliest requests.
DMA WE remains 80 ns. All three final FPGA builds pass.

Final tests use a frozen source snapshot at `sim_build/wd_pulse_final_validation`,
mounted as `/work` in the pinned test image. Independent STERM, DSACK32 and
DSACK16 pytest groups cover the complete DMA/timing matrix; the STERM group also
runs register timing. A separate legacy group covers the other RTL tests.
Final logs use `sim_build/wd-pulse-final-*.log`; JUnit files are under the
snapshot's `sim_build/final-*.xml`. Earlier intermediate runs are not final evidence.

The first complete final-snapshot run passed all original DMA and register
tests, but three timing cases hit a test-model `Timer` representation error
(`67.000000000007 ns` at 100 ps precision). Scheduling was corrected to integer
100 ps ticks, with no RTL changes. The complete 96-case timing matrix was then
rerun separately; its logs/JUnit names include `final-timing`. Preserve the
earlier logs as diagnostic history rather than counting them as passing runs.

Final FPGA build copies are under `sim_build/wd_pulse_final_builds/<device>`.
Run `tools/report_scsi_pins.tcl` from each fitted Quartus directory, then use:

```text
python tools/summarize_scsi_pins.py <report-directory> --profile pulse-margin
```

The summary now requires an explicit profile to avoid applying the revised
nominal widths to an older fit. Use `--profile register-fix` for historical
fits from the previous report.

## Remaining sign-off work

All three full FPGA builds completed successfully. Minimum internal reported
slack remains positive, with I/O coverage still incomplete:

| Device | Logic elements | Registers | Minimum reported slack | Estimated DMA RE low | Estimated register WE low |
|---|---:|---:|---:|---:|---:|
| 10M02 | 874 | 507 | 0.152 ns | 119.106 ns | 159.394 ns |
| 10M04 | 1,636 | 910 | 0.144 ns | 119.158 ns | 159.128 ns |
| 10M16 | 1,635 | 914 | 0.145 ns | 119.091 ns | 159.273 ns |

Pulse estimates are minima over the available operating corners, using
nominal width plus earliest rising data delay minus latest falling data delay
within each corner. This is the same diagnostic calculation as the previous
report, not complete external sign-off. The two extended pulses now have about
39 ns of calculated headroom before board and clock-uncertainty budgets.

These changes create nominal pulse-width headroom. Timing closure still needs
external board/load and clock-uncertainty budgets, data round-trip setup/hold,
CS/DACK relative edge timing and CPU/Ramsey interface constraints. In particular,
same-clock RTL assertion of DACK and RE/WE does not prove pin-level ordering
after unequal output delays. All functional I/O paths must be constrained or
explicitly justified before declaring the firmware timing-closed.
