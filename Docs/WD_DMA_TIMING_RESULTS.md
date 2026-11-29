# WD33C93A DMA timing results

Date: 2026-11-21. RTL baseline: `668fa81175537e572a15b345fcefbdbd4e1e2cba`.
Pinned cocotb/Icarus toolchain from `tools/toolchain.json`.

## Result

**48/48 new scenarios pass**, covering 1,584 byte handshakes. No RTL was changed.
These are digital RTL timing results, not post-fit or physical timing sign-off.

Follow-up: [register-read timing correction and fitted strobe analysis](WD_REGISTER_TIMING_FIX.md)
records the subsequent register-access tests, a reproduced late-data read
failure, its RTL correction, and fitted evidence for the remaining pulse-width work.

The existing regression also passes: **354/354 original DMA scenarios**, plus
all nine other pytest runners for the top-level, bus, FIFO and register tests.
The combined existing suite reported 15 passing runners in 482.54 seconds.
Results are in `sim_build/timing-functional-regression.xml` and the matching
log. The six new timing runners were excluded from this second invocation
because their complete matrix was run separately as described below.

| Measurement | Observed | WD33C93A requirement |
|---|---:|---:|
| DMA read RE low | 80 ns | At least 80 ns |
| DMA write WE low | 80 ns | At least 50 ns |
| Write data setup before WE rises | 55 ns | At least 25 ns |
| Read RE inactive interval | 160–760 ns | At least 100 ns |
| Write WE inactive interval | 200 ns | At least 100 ns |

Read data was unavailable until 70 ns after the handshake and released 5 ns
after RE rose. DREQ release was exercised at both 40 ns and 90 ns, independently
of data delivery. Four request offsets were tested in each direction with
STERM, DSACK32 and DSACK16 memory termination. Each case transferred 33 bytes
and used the existing Linux-compatible cleanup sequence and DMA scoreboards.

The measurements confirm that DMA RE has **zero nominal pulse-width margin**.
They do not yet justify a particular RTL change: external rise/fall delay,
clock variation and the resulting capture window must be budgeted. The tests
give a regression baseline against which such changes can be checked.

## Monitor validation

An isolated RTL copy removed RE assertion from `S2F_1`, shortening the pulse.
The selected test failed with `WD byte 0: strobe width 40.0 ns`, demonstrating
that the pulse-width monitor detects the intended defect. The production RTL
was not modified. The first isolated invocation encountered a Python import-path
collision; rerunning with the isolated copy mounted as the container root
resolved that setup error and produced the timing assertion above.

## Reproduction and artifacts

Run `pytest RTL/cocotb/DMA/test_dma.py -q -k wd_timing` in the pinned test image.
Six pytest runners each execute eight cocotb scenarios. The measured run took
75.74 seconds; aggregate output is `sim_build/wd-timing.log` and
`sim_build/wd-timing.xml`. Cocotb results, VCDs, payload/transaction records and
`wd_pins_*.json` measurements are under
`sim_build/cocotb_wd_timing_<direction>_<termination>/`.

Sampling uses 100 ps resolution and permits one tick of quantization; this is
not an electrical safety margin. Register-access timing, board propagation,
post-fit delays and metastability are not covered by this matrix.

See [the socket budget worksheet](TIMING_SOCKET_BUDGETS.md) for the Ramsey
derivation and the remaining data needed before memory I/O constraints can be
assigned defensible numerical values.
