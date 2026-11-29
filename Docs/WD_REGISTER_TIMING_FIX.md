# WD33C93A register-read timing correction

2026-11-21. Starting RTL: `668fa81175537e572a15b345fcefbdbd4e1e2cba`.

Follow-up: [pulse-width and recovery correction](WD_PULSE_MARGIN_RESULTS.md)
records the subsequent extension of DMA RE and register WE, including the
earliest-request recovery test and new fitted pulse estimates.

## Reproduction and correction

New socket-level tests exercise indirect register accesses at offsets 0x43 and
0x4B, with asymmetric data bytes, repeated accesses, and read responses at 20 ns
and the WD33C93A's permitted 180 ns access limit. They verify CS/DACK selection,
strobe width, write setup, read hold and returned CPU data. They do not emulate
the WD command processor or depend on a particular operating system.

Before the correction, **six scenarios passed and two failed**. Both 180 ns
read cases returned `00ff00ff` instead of the supplied byte. The earlier 20 ns
responses passed. The peripheral model intentionally leaves its bus undriven
until data becomes valid, exposing the premature capture.

`SCSI_SM_INTERNALS.v` now asserts `SET_DSACK` in `S2C_5`, one clock later than
`S2C_4`, and retains RE and chip select through that state. This gives the
following data-capture edge time to see the late WD response. Register-read
RE grows from 200 ns to 240 ns at 25 MHz. The state sequence, register mapping,
DMA logic and flush/STOP behavior are unchanged. CPU software receives an
ordinary wait for completion; no AmigaOS or Linux driver changes are required.

After the correction, **all eight register timing scenarios pass**. Measured
register writes remain 120 ns wide with 95 ns data setup; reads are 240 ns
wide and accept the 180 ns response with the model's 10 ns post-strobe hold.
The duplicate write cases in the matrix are independent of the read-access
parameter. Sampling resolution is 100 ps, not an electrical margin.

The shared board monitor now distinguishes CS-selected register handshakes from
DACK-selected DMA handshakes. It still rejects missing DMA acknowledge and
rejects simultaneous register selection and DMA acknowledge. Register accesses
are excluded from the DMA byte counters.

## FPGA builds

Full isolated compiles with pinned Quartus 22.1std.2 succeeded for all variants.

| Device | Logic elements | Registers | Minimum reported slack |
|---|---:|---:|---:|
| 10M02SCU169C8G | 869 | 506 | 0.152 ns |
| 10M04SCU169C8G | 1,639 | 909 | 0.143 ns |
| 10M16SCU169C8G | 1,606 | 913 | 0.145 ns |

Artifacts are under `sim_build/wd_register_fix_builds/<device>/Quartus/`.
These builds still have incomplete I/O constraints. Positive reported slack
does not establish board-level timing closure.

## Fitted strobe-path investigation

`tools/report_scsi_pins.tcl` reports rising/falling minimum/maximum paths from
the four SCSI sequencer output registers to IOR/IOW/CS/DACK for each available
operating corner. It applies temporary diagnostic bounds only in its STA
process; it does not export them into the project or production SDC. Missing
registers, ports or timing paths cause an error.

Run it from an already fitted Quartus directory:

```text
quartus_sta -t /path/to/tools/report_scsi_pins.tcl
python /path/to/tools/summarize_scsi_pins.py scsi_pin_reports --profile register-fix
```

The summary estimates low pulse width using:

```text
nominal RTL width + earliest rising data-path delay - latest falling data-path delay
```

It uses delays within the same operating corner and excludes common clock
insertion. This is a diagnostic bound, not a measurement or a complete
source-synchronous timing proof. It still needs clock uncertainty, edge
correlation, actual loads and board propagation reviewed. The register-read
nominal width in the summarizer is specific to the corrected RTL.

Worst calculated estimates over the reported corners of the new fits:

| Device | 80 ns DMA RE | 120 ns register WE |
|---|---:|---:|
| 10M02 | 79.288 ns | 119.286 ns |
| 10M04 | 78.941 ns | 119.178 ns |
| 10M16 | 79.059 ns | 119.312 ns |

Thus the current nominal-minimum pulses cannot yet be signed off against the
80 ns DMA-read and 120 ns register-write requirements. They are **not fixed by
the register-read correction**. The next targeted work is to extend those
pulses, check the FIFO capture/pointer and DACK ordering, rerun the timing
matrix, and budget the external round trip and clock uncertainty. Avoid
weakening constraints to hide the deficit.

## Test artifacts

The complete post-fix regression passes: **354 original DMA scenarios, 48 WD
DMA timing scenarios, eight WD register timing scenarios, and all nine other
pytest runners** for top-level, bus, FIFO and register coverage. Pytest reports
22 runners passing in 576.12 seconds. Aggregate results are preserved in
`sim_build/wd-register-fix-regression.xml` and the matching log.

`sim_build/wd-register-timing.log` preserves the pre-fix failures;
`sim_build/wd-register-timing-fixed.log` records the targeted pass. New cases
are in `RTL/cocotb/DMA/cocotb_wd_register_timing.py` and run via
`pytest RTL/cocotb/DMA/test_dma.py -q -k wd_register_timing` in the pinned image.
Pin measurements use `wd_register_pins_*.json`; transaction records have a
different prefix so they do not overwrite the measurements.
