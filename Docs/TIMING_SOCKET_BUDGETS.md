# Socket timing budget worksheet

2026-11-21. Working derivations for the [timing closure plan](TIMING_CLOSURE_PLAN.md).
These are not yet production SDC constraints. Unknown controller/board delays
are deliberately left symbolic rather than replaced with zero.

2026-11-22 update: provisional numerical bounds have now been selected and
stored in [the timing assumptions profile](TIMING_ASSUMPTIONS.md). The
derivations below still apply; the new estimates are not measured guarantees
and have not been loaded into production SDC.

## Ramsey memory accesses

Reviewed the public [Ramsey chip specification](https://megaburken.net/~patrik/A3000/390541-0x_Ramsey_specification.pdf),
printed pages 6-35–6-41, including standard accesses, page hits, refresh and
burst timing. The supplied scan gives cycle relationships, but does not provide
a complete min/max propagation table for the SDMAC socket.

Important distinctions:

- Figure 6-15 is the starting point for non-burst, page-mode-off accesses.
  It separately marks RAS and CAS launch, read-data availability, write data
  and STERM. Its 16 MHz skipped phase must not be applied to the 25 MHz view.
- Figure 6-16 covers page hits and mixed reads/writes. Static-column address
  access and write recovery replace a simple RAS-only access calculation.
- Figure 6-17 shows refresh sequencing. Figure 6-18 closes an open page.
  These affect when an access can begin/complete, not just a fixed pin delay.
- Figures 6-19/20 describe burst transfers; these must not be used to shorten
  the current SDMAC's non-burst DMA timing.
- Labels **27 and 30** on data capture are references to CPU timing parameters,
  not literal 27 ns and 30 ns specifications. Numeric conversion requires the
  applicable CPU grade and receiving edge.
- Page 6-35 specifies DMA address advancement at AS rising while DMAEN is low.
  It also distinguishes -04 longword alignment from -07 word alignment and
  the -07 two-byte increment when A1 is high. Keep these existing test cases.

For each target profile, set time zero to the relevant motherboard clock edge
and determine latest/earliest launch times **at the DRAM pins**. For the example
TC514402-80 read, using the datasheet prerequisites:

```text
latest_DRAM_valid = max(RAS_fall_latest + 80 ns,
                        CS_fall_latest + 20 ns,
                        column_valid_latest + 40 ns,
                        OE_fall_latest + 20 ns)

latest_socket_valid = max(latest_DRAM_valid + F245_data_delay_max,
                          F245_enable_latest + F245_enable_delay_max)
                      + motherboard_data_delay_max

latest_FPGA_valid = latest_socket_valid + adapter_data_delay_max
```

This is a conditional read-window derivation, not permission to ignore RAS/CS
spacing, page state or write recovery. Include the applicable last-write access
bound for read-after-write cycles. A page hit uses the corresponding column
and recovery bounds with the row already open.

For hold, find the **earliest** socket-data change through every applicable
mechanism: column-address change (5 ns DRAM hold for the example part),
CS/OE release (output can become invalid immediately where the specified
minimum is zero), buffer disable and bus ownership change. Add minimum path
propagation, then compare to the FPGA capture edge and hold requirement.
Using maximum access time for both setup and hold is incorrect.

For writes, refer data setup/hold to the selected DRAM write event and carry
it backwards through the 74F245, motherboard and adapter. The example part's
0 ns setup / 15 ns hold does not mean FPGA data may change immediately at
termination: write-command propagation and CPU/SDMAC cycle release still matter.

### Missing values before numeric SDC conversion

| Quantity | Required evidence |
|---|---|
| CPUCLK/CLK90 to Ramsey RAS, CAS, address and BUFEN min/max | Controller electrical specification or justified measured bounds, by revision and mode |
| Ramsey STERM assertion/release relative to CPUCLK | Receiver edge, propagation bounds and applicable cycle diagram |
| Motherboard 74F245 data/enable/disable timing | Fitted manufacturer/grade and load; use all relevant paths |
| Motherboard/adapter clock-to-data skew | Board connectivity and bounded propagation, including bus switches |
| Actual RAM profile | Part, speed grade, page/static-column mode and recovery parameters |
| Other DMA targets | Separate Chip RAM / expansion-target acknowledgement and data windows |

The current transaction-level memory model supplies data early and holds it
through AS release. It verifies transfer sequencing but does not establish
these setup/hold bounds. Do not convert its convenient stimulus delays into
board specifications.

## WD33C93A DMA model now implemented

The new `test_wd_timing` matrix covers both directions, STERM/DSACK32/DSACK16,
four request offsets (0/7/19/31 ns), and DRQ release at 40/90 ns after the active
handshake. Each case transfers 33 bytes with Linux-compatible flush/STOP cleanup.
It reuses the full payload, address, ownership, transfer-count and memory-span
scoreboards. The original peripheral model and regression matrix remain intact.

The separate model supplies read data only after 70 ns, releases it 5 ns after
RE rises, and checks minimum read/write pulse widths, write-data setup, DACK
ordering and inactive strobe intervals. DRQ and read-data events are independent;
a 90 ns DRQ release can occur after the active strobe ends. Pin measurements
are saved as `wd_pins_*.json` in each simulator build directory.

Timing checks sample at 100 ps, matching simulator precision. Comparisons allow
one tick of sampling quantization; that allowance is **not** a hardware margin.
Data before validity is undriven rather than optimistically supplied early.
The model does not assert an unbounded WD maximum time before a new request.

This phase covers DMA, not WD register-access timing. It also does not include
post-fit FPGA delays, analogue thresholds, board propagation, metastability,
or environmental variation. Even a measured 80 ns RTL RE pulse only meets the
nominal 80 ns requirement; physical pulse-width margin remains to be established.
