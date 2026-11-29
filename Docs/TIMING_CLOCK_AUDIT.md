# First timing implementation: clock constraints

2026-11-21; fitted RTL baseline `668fa81175537e572a15b345fcefbdbd4e1e2cba`.

## Changes and validation

The existing SDC entry point now loads maintained clock and legacy-exception files. PLL clocks and uncertainty are derived by Quartus. Undefined `CLK_6_25M` references were removed. The existing flash oscillator definition is conditional on its fitted pin being present. Related PLL phases remain timed against one another and SCLK. Existing IP exceptions are preserved, explicitly pending a separate CDC audit.

Ran pinned Quartus 22.1std.2 `quartus_sta RESDMAC --do_report_timing` against isolated copies of all three previously fitted databases. Original fits/reports remain in `sim_build/rtl_style_builds`; new results are in `sim_build/timing_clock_audit`, with logs `sim_build/timing-clock-10M*.log`.

| Device | STA errors | Minimum reported slack | Unconstrained inputs / outputs |
|---|---:|---:|---:|
| 10M02SCU169C8G | 0 | 0.151 ns | 66 / 62 |
| 10M04SCU169C8G | 0 | 0.150 ns | 66 / 62 |
| 10M16SCU169C8G | 0 | 0.151 ns | 66 / 62 |

This was **reanalysis of existing placement/routing**, not a new full compile. Reported minimum slack is unchanged. Quartus still warns that setup and hold are incompletely constrained; there are also existing project/IP assignment warnings. No external timing closure is claimed. No RTL changed, so behavioral simulation was not repeated for this clock-only step.

`tools/check_timing.py` summarizes slack and input/output coverage from a report and its adjacent summary. `--signoff` fails on the current incomplete coverage. Missing/malformed reports fail rather than passing silently. The tool does not replace review of exceptions, clock relationships, unconstrained internal paths, operating corners or stale reports.

Example, from the repository root:

```powershell
python tools/check_timing.py sim_build/timing_clock_audit/10M02SCU169C8G/Quartus/output_files_10M02SCU169C8G/RESDMAC.sta.rpt --signoff
```

## Interface inventory for the next constraints

All budgets below are pending; none are implemented as artificial zero-delay constraints. Sources and numerical device requirements are in [the timing plan](TIMING_CLOSURE_PLAN.md).

| Ports | External role / reference | Remaining work |
|---|---|---|
| `SCLK` | CPUCLKB, 25 MHz | Bound CPU/socket skew and input jitter; verify board clock path |
| `ADDR[6:2]`, `R_W_IO` | CPU launch on rising clock; R/W also driven during DMA | CPU min/max arrival plus board path; DMA direction setup/release |
| `_AS_IO`, `_DS_IO` | CPU falling-edge launch; SDMAC DMA strobes | Both ownership directions, pulse widths and release |
| `DATA_IO[31:0]` | CPU writes, CPU read responses, DMA memory reads/writes | Separate CPU and Ramsey/other-target windows; data hold and output-enable turnaround |
| `_DSACK_IO[1:0]` | CPU response outputs; memory termination inputs | Falling-edge recognition, asynchronous handshake, open-drain release |
| `_STERM` | Synchronous memory termination | Rising-edge target window and actual FPGA capture path |
| `_CS` | Fat Gary slave select | Decode delay and stability relative to CPU access |
| `_BERR` | Bus error / termination | Protocol handling and capture window |
| `_BR`, `_BG`, `_BGACK_IO` | Buster arbitration and shared ownership | Grant synchronization, release and no-overlap checks; no assumed fixed arbitration latency |
| `_DMAEN`, `_SIZ1` | Ramsey DMA address/size control | Controller setup/hold around DMA cycle boundaries |
| `_DREQ` | WD asynchronous request | Synchronization audit, request hold/latency and phase sweeps |
| `_DACK`, `_CSS`, `_IOR`, `_IOW` | WD host strobes | Pin pulse widths, relative ordering, inactive intervals |
| `PD_PORT[15:0]` | Peripheral bidirectional bus; WD uses low byte | Strobe-relative access/setup/hold; separately inspect upper-byte connectivity and fitted use |
| `INTA`, `_INT` | WD interrupt input / system interrupt output | Asynchronous propagation, release and receiver requirements |
| `_RST` | System reset | Assertion pulse and release recovery/removal in each domain |
| `IORDY`, `INTB`, `JP`, `PIN_D8`, `INC_ADD`, `CSX1`, `CSX0` | Additional socket inputs | Trace fitted use and schematic straps before declaring any unused or exempt |

Next milestone: extract numerical Ramsey/socket windows and add worst-case WD timing checks to the existing test model. In particular, its peripheral model currently supplies DMA read data immediately after detecting the strobe and releases DREQ after 20 ns. That does not exercise the WD33C93A's 70 ns read-access bound or 90 ns request-release bound. These tests should precede decisions to extend strobes or move capture edges.

Follow-up: the separate worst-case DMA timing matrix is now implemented; see
[WD DMA timing results](WD_DMA_TIMING_RESULTS.md). The original functional
model remains available. [Socket budget derivations](TIMING_SOCKET_BUDGETS.md)
record the Ramsey diagrams and the propagation bounds still needed for SDC.
