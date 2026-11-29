# Timing research and constraint plan

Latest progress: [29 November results](TIMING_RESUME_RESULTS.md) and
[A3000/A3000T accelerator validation plan](ACCELERATOR_COMPATIBILITY.md).
The dated baseline and research below are retained for context.

Date: 2026-11-21. Baseline: `668fa81175537e572a15b345fcefbdbd4e1e2cba`.

Status: research and implementation plan. No RTL, PLL or production SDC changes are made by this document. Timing closure is not yet demonstrated.

## 1. Current position

The existing builds report approximately 0.150–0.151 ns minimum slack, but each reports **66 unconstrained inputs and 62 unconstrained outputs**. Bidirectional pins participate in both categories. These results establish neither socket timing nor reliable operation on hardware. The functional baseline remains 354 DMA cases and 12 existing regression tests passing; those tests do not model all electrical timing limits.

`Quartus/RESDMAC.out.sdc` defines a 40 ns SCLK and manually describes PLL clocks. Its input/output-delay sections are empty. It also refers to `CLK_6_25M` in uncertainty assignments without defining that clock. Existing flash/synchronizer false paths require review against the fitted hierarchy for each FPGA variant.

`Quartus/IP/Common/attpll.v` specifies a 40,000 ps input period and output shifts of 5,000, 10,000 and 15,000 ps. The RTL uses multiple phases and both clock edges. These are related clocks, not independent asynchronous domains. **Start with a 25 MHz hardware profile.** A 16 MHz profile requires checking PLL configuration, lock range, phase relationships and simulation behavior; changing only `create_clock` is insufficient.

## 2. External requirements

### MC68030 at 25 MHz

The following values are from the **25 MHz column** of the [Motorola/NXP MC68030 electrical specification](https://www.nxp.com/docs/en/data-sheet/MC68030EC.pdf), also stored as `Docs/MC68030EC.pdf`. PDF pages 8–11 were checked visually. Use the [MC68030 user manual, bus-operation section](https://www.nxp.com/docs/en/reference-manual/MC68030UM.pdf) to select the applicable cycle and edge.

| Parameter | Requirement | Constraint implication |
|---|---|---|
| Clock period | At least 40 ns | Baseline SCLK period |
| #6: rising clock to address/function/size valid | 0–20 ns | CPU-to-SDMAC input arrival, plus external skew and propagation |
| #9: falling clock to AS/DS assertion | 3–18 ns | Falling-edge input arrival |
| #12: falling clock to AS/DS negation | 0–18 ns | Release and hold analysis |
| #23: rising clock to write-data valid | At most 20 ns | Maximum CPU write-data arrival; do not invent an unspecified minimum |
| #27: read-data setup before falling clock | At least 2 ns | SDMAC-to-CPU read-data deadline |
| #29: asynchronous-cycle data hold after AS/DS negation | At least 0 ns | Protocol-relative release requirement |
| #30: synchronous-cycle data hold after falling clock | At least 8 ns | Separate synchronous-cycle requirement |
| #47A/#47B: asynchronous control setup/hold around falling clock | 2/8 ns | DSACK recognition when the specified sampling window is met |
| #60/#61: synchronous input setup/hold around rising clock | 2/8 ns | Relevant to STERM-class synchronous termination |
| #33/#34: falling clock to CPU BG assertion/negation | 0–20 ns | CPU arbitration timing, not a bound on Buster's secondary grant |

The asynchronous DSACK protocol also specifies data arrival relative to DSACK (#31, 28 ns maximum), subject to the datasheet's sampling qualifications. Do not combine that allowance with a different cycle's setup rule to manufacture extra slack. Review note 2 and the actual sampling edge. Synchronous inputs must satisfy the applicable rising-edge rules while AS is active.

There are two distinct roles: SDMAC responds to CPU accesses, and SDMAC becomes a bus master for DMA. CPU output delays characterize the first role's inputs; they do **not** characterize memory data arriving during DMA. Bidirectional pins need coverage in both roles, including output-enable turnaround.

### A3000 memory, Ramsey and Super Buster

The local [A3000 schematics](../Docs/Commodore/A3000.pdf), PDF page 16 (drawing 313311, sheet 18), show Ramsey controlling the DRAM and U891–U894 **74F245** buffers between DRAM data and the system bus. RAS/CAS, address, direction and buffer-enable paths contribute to the access window. The A3000T service manual's Ramsey section, printed page 2-58, documents 80 ns DRAM configurations; this is supporting family documentation, not proof of a particular A3000's installed chips.

For a concrete static-column example, the [Toshiba TC514402 datasheet](https://www.electrokit.com/upload/product/41013/41013471/TC514402AZ-80.pdf), printed A-446–A-448, gives these **-80 grade, 5 V ±10%, 0–70°C** values:

| Parameter | Value |
|---|---|
| Random read/write cycle | 150 ns minimum |
| Static-column cycle | 45 ns minimum |
| Access from RAS | 80 ns maximum |
| Access from CS | 20 ns maximum |
| Access from column address | 40 ns maximum |
| Access from OE | 20 ns maximum |
| Output disable | 0–20 ns |
| Data hold from column-address change | 5 ns minimum |
| Write-data setup/hold | 0/15 ns, relative to the specified write event |

These values are an example part profile, not an assertion that every machine uses this part. Fast-page and static-column devices, density, speed grade and Ramsey mode must be identified separately. A bare “80 ns RAM” label does not define column access, hold, write or turnaround timing.

SDMAC does not drive DRAM RAS/CAS directly. The required FPGA input budget is the **Ramsey-to-DRAM-to-buffer-to-socket data-valid window**, relative to the chosen acknowledge and capture edge. Derive each applicable access bound from the controller's launch event, DRAM parameter, buffer delay and board propagation. Include earliest data invalidation for hold analysis. Do not use `set_input_delay 80` relative to SCLK as a shortcut.

The [Ramsey specification](https://megaburken.net/~patrik/A3000/390541-0x_Ramsey_specification.pdf), [Super Buster specification](https://www.devili.iki.fi/mirrors/haynie/chips/buster/docs/buster2.pdf), and [A3000 local-bus specification](https://www.devili.iki.fi/mirrors/haynie/systems/amiga3k/docs/a3kcpu.pdf) are the controller references for the next detailed budget extraction. Numerical socket bounds remain an open deliverable; the RAM table alone does not supply them.

Super Buster arbitrates access and mediates other bus resources. The grant presented to SDMAC must be modeled at that interface, rather than assigning the CPU BG delay to it. Grant latency, wait states, refresh stalls and competing owners are protocol cases. Electrical setup/hold after a granted transfer is a separate obligation. Cover Ramsey Fast RAM, Chip RAM and supported expansion-memory termination separately; retain DSACK16, DSACK32 and STERM coverage.

### WD33C93A

Use the **A variant** as the A3000 baseline. The [Western Digital manufacturer datasheet](https://ftpmirror.your.org/pub/misc/bitsavers/components/westernDigital/WD33C93A_SCSI_Bus_Controller_1991.pdf), sections 9.1.3–9.1.8, was downloaded and the relevant timing tables visually checked. Do not silently substitute WD33C93B timing.

| Operation / parameter | Requirement |
|---|---|
| DMA read: RE low width | At least 80 ns |
| DMA read: RE low to data valid | At most 70 ns |
| DMA read: data invalid after RE high | 5–40 ns |
| DMA write: WE low width | At least 50 ns |
| DMA write: data setup/hold at WE high | At least 25/0 ns |
| DMA: inactive RE or WE interval | At least 100 ns for the corresponding repeated operation |
| DMA: DACK low to active read/write strobe | At least 0 ns |
| DMA: strobe high to DACK high | At least 0 ns |
| DMA: active DACK/strobe to DRQ high | 40–90 ns |
| DMA: DACK high to DRQ low | At least 30 ns |
| DMA read: DRQ high interval | At least 100 ns |
| Indirect register write: WE low width | At least 120 ns |
| Indirect register write: data setup/hold at WE high | At least 70/0 ns |
| Indirect register read: nominal specified access bound | 180 ns |
| Indirect register read: read-strobe interval | 180 ns minimum, 10,000 ns maximum |
| Indirect register read: data invalid after RE high | 10–40 ns |
| Register accesses: strobe high to next RE/WE low | At least 100 ns |

The indirect-read table has awkward printed labels; cross-check its waveform and the direct-read table before encoding the assertions. Respect the stated DRQ/DACK loading assumption (1 kΩ) and the datasheet's operating conditions.

The WD peripheral clock is asynchronous to SCLK. Host data timing is referenced to RE/WE/DACK, not to an invented phase relationship between its oscillator and SCLK. Use strobe-relative checks plus FPGA path analysis. Analyze register accesses separately from DMA.

The current FSM appears to provide **two SCLK periods (80 ns) for DMA RE** and **three periods (120 ns) for register WE**. These nominal widths equal the respective minima. Confirm this at the external pins: unequal rise/fall delays and clock variation can reduce the usable pulse. This is a priority for investigation, not yet a measured hardware failure.

### Replacement board

`KiCad/ReSDMAC.sch` specifies SN74CBTD16210 switches U3–U6. The [TI datasheet](https://www.ti.com/lit/ds/symlink/sn74cbtd16210.pdf) describes the quoted 0.25 ns propagation figure as a calculated RC value with an ideal source and specified load. It is not a complete board-delay allowance. Include the real source impedance, load, socket traces and signal thresholds. If switch enables are dynamic, include enable/disable timing; distinguish these from FPGA tri-state controls. Model open-drain release using pull-ups and capacitance rather than assuming a push-pull rising edge.

## 3. Constraint structure

Proposed files, to be introduced after reviewing the budgets:

| File | Responsibility |
|---|---|
| `Quartus/constraints/clocks.sdc` | Base clock, actual PLL-generated clocks, uncertainty, conditional flash clock |
| `Quartus/constraints/board_25mhz.tcl` | Explicit min/max propagation, clock skew, load and margin parameters with sources |
| `Quartus/constraints/cpu_slave.sdc` | CPU launch/capture windows, register response and bus release |
| `Quartus/constraints/dma_master.sdc` | Memory target profiles, acknowledgements and DMA bus outputs |
| `Quartus/constraints/scsi.sdc` | Strobe/data path budgets and turnaround; complemented by waveform assertions |
| `Quartus/constraints/exceptions.sdc` | Narrow, justified CDC/reset exceptions only |

Use `derive_pll_clocks` and `derive_clock_uncertainty` supported by the pinned Quartus **Standard** flow, checking the emitted clocks and avoiding duplicate definitions. See the [Standard Edition Timing Analyzer guide](https://www.intel.com/programmable/technical-pdfs/683068.pdf). Keep SCLK and PLL phases related. Account separately for external clock skew and extra measured uncertainty without counting either twice.

For a synchronous external source, using the FPGA reference edge as time zero:

```text
input_max = latest external launch-clock offset + tCO_max + data_path_max
input_min = earliest external launch-clock offset + tCO_min + data_path_min

output_max = receiver_setup + data_path_max - earliest receiver-clock offset
output_min = data_path_min - receiver_hold - latest receiver-clock offset
```

Use explicit `-min` and `-max`; a negative output minimum is legitimate. Select rising/falling reference edges correctly. Use separate views or additive edge constraints where roles differ, and inspect reported launch/capture edges. Do not force dynamic ownership constant merely to remove paths. Missing minimum specifications require a documented conservative bound or further evidence.

For WD DMA reads, prove that the capture edge is later than outgoing RE delay + 70 ns device access + returning data delay + FPGA setup/margin. Also prove capture precedes earliest data invalidation, including the 5 ns minimum hold from RE release. For writes, prove data is valid at the WD pins at least 25 ns before WE rises (70 ns for register writes). A fixed periodic generated clock on a conditional strobe is not automatically a valid model; use event-specific timing reports and assertions where SDC cannot express the protocol.

Audit `DREQ`, grant, acknowledge and reset handling individually. `CDREQ_` sampling and the subsequent FSM are not automatically a recognized two-register synchronizer. Preserve timing between related phase registers. Review asynchronous `INCFIFO`/`DECFIFO` clears and AS-driven resets for recovery/removal and pulse width. Cut only an established asynchronous first-stage path, with its synchronization/protocol justification recorded. Do not blanket-false-path external controls or use multicycle exceptions without proven capture enables and corresponding hold analysis.

## 4. Implementation order and acceptance

1. **Freeze and report the baseline.** Archive the fitted clock/path reports for all three devices. Produce a port inventory: direction, owner, reference event, min/max requirement, source, exception and unresolved parameter. Verify exact fitted device/speed grades and clock routing.
2. **Complete socket budgets.** Extract Ramsey/local-bus timing diagrams into numerical read/write windows. Identify the intended motherboard revision, RAM/Ramsey/WD parts, board revision, loads and clock skew. Keep unknowns explicit; provisional assumptions must not be presented as sign-off limits.
3. **Repair clock constraints and reporting.** Replace stale clock names/manual duplication, verify every generated phase, retain conditional IP constraints and add automated checks for missing objects, ignored constraints and unconstrained paths. Build each variant before changing RTL.
4. **Add CPU and DMA interface constraints.** Cover min/max, falling edges, synchronous/asynchronous termination, bidirectional data and output enables. Analyze supported target profiles independently where necessary. Record real violations rather than weakening requirements to obtain green reports.
5. **Add WD timing verification.** Extend the existing external-pin model to exercise 70 ns DMA read access, delayed DRQ release up to 90 ns, earliest data release, register-access timing, request phase sweeps and minimum inter-strobe intervals. Preserve the original functional suite. Assert pin-level pulse widths, data setup/hold, DACK ordering and bus contention. Analyze minimum and maximum fitted path delays; use post-fit timing simulation where supported and practical.
6. **Fix demonstrated violations.** Potential changes include longer strobes, later read capture, earlier write-data launch, explicit turnaround, improved synchronizers or shorter phase-to-phase logic. Choose from measured failing paths. Preserve register semantics, flush/STOP ordering and existing AmigaOS/Linux behavioral compatibility; do not require driver changes.
7. **Sign off the supported profiles.** Require nonnegative setup, hold, recovery/removal and pulse-width slack at supported corners on 10M02/10M04/10M16; reviewed coverage of every functional I/O path; no unexplained exceptions; passing original and new timing tests. Then validate pin timing and sustained bidirectional DMA on hardware, including contention and RAM refresh. Evaluate 16 MHz as a separate profile after PLL verification.

The first implementation milestone should deliver **correct clocks, a reviewed interface budget table and an honest list of timing failures**. Timing closure follows from fixing those failures. Positive internal slack or an empty unconstrained-path report obtained through broad exceptions is not sufficient.
