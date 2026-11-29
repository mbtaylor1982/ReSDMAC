# Retaining register-write data — 29 November 2026

Follow-up: [SCSI turnaround audit](SCSI_TURNAROUND_AUDIT.md) checks driver
ownership and fitted high-Z timing, with explicit WD release assumptions.

## Change and rationale

This implements the follow-up to [WRITE_HOLD_AUDIT.md](WRITE_HOLD_AUDIT.md),
starting from commit `a32bf9f`. The former fast-master case provided only 15 ns
of nominal WD write-data hold and failed the conservative loaded screen.

The SCSI transmit latch now stops updating during the final register-write hold
interval. It samples while internal WE is active, then retains its byte until
CPU2S releases the output gate. Outside CPU2S, including FIFO-to-SCSI DMA, its
sampling behavior is unchanged. Internal WE is passed through the datapath;
no external pins, software registers or sequencer states change.

The earlier suggestion to use LS2CPU directly was rejected during implementation:
AS release clears that acknowledgement asynchronously. A fast master can make
the pulse disappear before the next transmit-latch clock edge. Registered WE
provides a persistent enable condition across the hold interval instead.

There are **no additional wait states or handshake cycles** in this change.
The sequencing costs recorded in the previous timing step remain unchanged.
Both software DMA/flush protocol models continue to use the existing interface.

## Tests

The write-hold suite now requires the 25 ns nominal guard for both documented
68030 completion and the deliberately fast, unqualified master. Before the RTL
change, six cases passed and all six fast-master cases failed this guard.

The strengthened suite also:

- Exercises both register offsets and three CPU launch phases.
- Presents write data only 7 ns before DS assertion, checking at least 70 ns
  of WD write setup rather than relying on early-valid input data.
- Poisons CPU data and changes the register lane after cycle completion.
- Alternates three differing writes with reads of different data, including
  20 ns and 215 ns read responses, checking returned data and bus contention
  when the WD drives. This is ordinary-cycle coverage, not a complete physical
  turnaround/reset proof.

All twelve cases now pass: 36 writes retain data for **30 ns**, and their minimum
observed WD setup is **145 ns**. All 36 interleaved reads return the correct byte.
The five focused register launchers passed; the final stronger hold/turnaround
launcher was rerun successfully after its extra assertions were added.
Legacy/tool tests passed all eighteen pytest tests. The three termination shards
each passed eight tests, including all 354 original DMA cases, 96 WD timing
cases and the existing accelerator/margin cases. Overall, **47 unique pytest
tests passed with no failures or skips** across the disjoint runs. The final
strengthened audit launcher was additionally rerun successfully; it is not
double-counted. The termination shards took 588.99 s (STERM), 583.21 s (DSACK32)
and 605.42 s (DSACK16).

## Fitted results

All three devices were freshly fitted, then analyzed with 10/30/60 pF loading
using the same provisional assumptions and report generation as the previous
step. Source hashes match the current RTL exactly. The timing analyzer now
requires event model `retained-register-write` for these fits. Its default CPU
contract remains `unqualified`; retention itself now prevents the early TX
change, so no 68030-specific completion assumption is needed.
Re-analyzing the previous three-device fits with their historical event model
reproduced every earlier conservative margin exactly.

| FPGA | Internal minimum slack (ns) | Base register-write hold (ns) | Stress register-write hold (ns) |
| --- | ---: | ---: | ---: |
| 10M02SCU169C8G | 0.153 | 22.367 | 13.454 |
| 10M04SCU169C8G | 0.144 | 21.176 | 12.152 |
| 10M16SCU169C8G | 0.151 | 22.147 | 13.314 |

All rows in the current conditional SCSI screen pass for base and stress.
These are calculated margins, not measured hardware performance or sign-off.

The new `report_scsi_tx_enable.tcl` checks production-clock paths from both WE_o
and CPU2S_o to all eight TX registers. Each device reports 48 setup and 48 hold
paths across the three corners, without artificial max/min-delay overrides:

| FPGA | Worst enable setup slack (ns) | Worst enable hold slack (ns) |
| --- | ---: | ---: |
| 10M02 | 19.649 | 16.006 |
| 10M04 | 20.004 | 15.236 |
| 10M16 | 19.107 | 15.458 |

The build workflow now runs this check and archives the reports. Missing paths,
unexpected endpoint counts or negative slack fail the check.

## Reproduction and evidence

The pinned simulation and Quartus images remain those listed in
[TIMING_RESUME_RESULTS.md](TIMING_RESUME_RESULTS.md). Generated evidence is local
under ignored `sim_build/`:

- `write-hold-fix-before.log`: six pre-fix hold failures.
- `write-hold-fix-focused.log`/`.xml`: register regression.
- `write-hold-fix-setup-turnaround.log`/`.xml`: final strengthened hold suite.
- `write-hold-fix-{sterm,dsack32,dsack16,legacy-tools}.log`/`.xml`: disjoint
  regression runs covering the remaining tests.
- `write_hold_fix_fits/<device>/`: source hashes, fit/load logs, enable reports,
  loaded pin/data reports, and base/stress screening JSON with report hashes.

```sh
pytest RTL/cocotb/DMA/test_dma.py::test_write_hold_audit tools -q
python tools/check_scsi_interface.py sim_build/write_hold_fix_fits/10M04SCU169C8G/loads --scenario stress --event-model retained-register-write --output sim_build/retained-write-stress.json
```

Run the dedicated path check from a fitted Quartus directory:

```sh
quartus_sta -t /path/to/tools/report_scsi_tx_enable.tcl
```

## Remaining closure work

There are still **66 unconstrained inputs and 62 outputs**. Passing the current
SCSI screen does not close CPU input/output timing, read gating, physical output
enable/turnaround, reset/CDC or board-level behavior. The fast-master stimulus
is sensitivity testing, not certification of any named accelerator.

Next, audit output-enable/turnaround constraints and begin the reviewed CPU-side
I/O constraints, keeping stock CPU timing and accelerator-facing assumptions
explicit. Validate on A3000/A3000T hardware before claiming compatibility.
