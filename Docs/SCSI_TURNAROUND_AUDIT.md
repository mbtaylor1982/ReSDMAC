# SCSI bus-turnaround audit — 29 November 2026

## Outcome

No production RTL change is justified by this bounded audit. Register traffic
that preserves WD address hold passes the tested turnaround envelope, including
an assumed 80 ns WD output-release delay. An unrestricted early-completion
stimulus has a small negative fitted stress margin, but also violates WD address
hold. It must not be presented as a demonstrated failure of a supported CPU or
accelerator.

This follows the [retained-write fix](WRITE_HOLD_FIX_RESULTS.md), commit `0cb33b8`.
The current production RTL and FPGA fits were reused unchanged.

## What the WD specification does and does not establish

The [WD33C93A datasheet](https://ftpmirror.your.org/pub/misc/bitsavers/components/westernDigital/WD33C93A_SCSI_Bus_Controller_1991.pdf),
section 9.1.4 (PDF page 40), gives 10–40 ns from RE high to **data invalid**.
Section 9.1.8 gives 5–40 ns for DMA reads. Neither entry explicitly states a
host-data high-impedance deadline. This audit therefore treats release at 40 ns
as a provisional interpretation, not a guaranteed electrical disable limit.
Release at 80 ns is an additional engineering sensitivity assumption.

For indirect register reads, A0 must remain valid until RE rises, and the next
RE/WE assertion requires at least 100 ns recovery. A data-access maximum is not
a minimum output-enable delay: the test lets WD drive immediately at RE assertion,
initially with invalid data, then supplies the correct byte after 180 ns.

The existing assumptions JSON is unchanged. Its `wd_read_release` wording should
not be used to promote data-invalid timing into an established high-Z guarantee.
Identify the installed WD revision and obtain an explicit disable specification
or measurements before sign-off.

## Test coverage and observations

A passive test-wrapper signal exposes the FPGA's actual PD output enable.
Ownership is checked every 100 ps independently of the resolved data value.
A negative control drives the same byte from both devices: the bus remains
resolved, while the enable observations correctly reveal overlapping drivers.
There are no hierarchical deposits or changes to the production RTL.

The suite covers 36 scenarios: two CPU launch phases, zero/40 ns optional idle,
three assumed WD release delays (10/40/80 ns), and three completion models.
Each scenario performs four reads and four writes with changing bytes and both
register offsets. The driver's old unconditional 80 ns idle is removed, and the
test does not wait for WD release before starting the next CPU transaction.

| Completion model | Description | Observed WD address-hold violations |
| --- | --- | ---: |
| Transactional | Existing harness completion convention | 0 |
| Fast, address-safe | Early completion, but retain address until RE rises before changing it | 0 |
| Unrestricted fast | Early completion without preserving WD address hold | 36 across 12 scenarios |

The fast models are synthetic sensitivity cases, not certifications of CPU
sampling/setup behavior or named accelerators. The address-safe variant preserves
the tested WD address requirement; it does not establish an entire legal CPU bus
contract. The unrestricted case is retained as a diagnostic, with its violations
recorded rather than silently ignored.

The address monitor observes CPU A3, the harness's register-selection proxy.
The WD model has no separate physical A0 input or motherboard address-buffer
model. Confirm the actual A0 routing/retiming before translating these modeled
address violations into a claim about an accelerator on a real machine.

No driver overlap occurred in the 36 traffic scenarios. Both address-safe models
provided at least 160 ns of strobe recovery; the unrestricted model provided
120 ns. Minimum observed idle gaps between the two drivers were:

| Model | Assumed WD release (ns) | Read-to-write gap (ns) | Write-to-read gap (ns) |
| --- | ---: | ---: | ---: |
| Transactional | 80 | 70 | 170 |
| Fast, address-safe | 80 | 70 | 130 |
| Unrestricted fast | 80 | 30 | 130 |
| Fast, address-safe | 40 | 110 | 130 |
| Unrestricted fast | 40 | 70 | 130 |

## Fitted envelope

The analyzer uses the explicit **Output Enable Times / Output Disable Times**
and minimum-time sections in saved Quartus datasheet reports, including the
0-to-high-Z and 1-to-high-Z columns. It does not equate a generic data-path delay
with output-disable time. It checks all eight WD-connected pins and the clock
reference. Quartus references SCLK; the 10 ns CLK90 phase is removed because it
is already present in the simulated enable-event times.

The calculation combines cross-corner extremes, the existing base/stress loads,
derived clock uncertainty and saved reserves. A full round-trip routing allowance
is conservatively subtracted in both directions. The read-to-write budget adds
the earliest FPGA enable delay and subtracts the latest outgoing RE-release
delay; the reverse budget adds the earliest RE assertion delay and subtracts
the latest FPGA high-Z delay. These are conditional sampled-traffic envelopes,
not complete interface constraints or transmission-line analysis.

Worst stress margins with **80 ns assumed WD release**:

| FPGA | Address-safe read-to-write (ns) | Address-safe write-to-read (ns) | Unrestricted fast read-to-write (ns) |
| --- | ---: | ---: | ---: |
| 10M02 | 37.778 | 94.020 | -2.222 |
| 10M04 | 36.609 | 93.059 | -3.391 |
| 10M16 | 36.882 | 92.355 | -3.118 |

All address-safe rows pass both base and stress screening. At 40 ns assumed
release, even unrestricted-fast read-to-write margins are positive (36.6–37.8 ns).
The analyzer keeps `signoff: false` and returns a nonzero overall status for the
negative unrestricted stress rows. Its separate `address_safe_screen_passed`
field is true. Neither result resolves the missing WD high-Z guarantee.

## Validation and reproduction

- Final turnaround suite: **37 cocotb cases passed** (36 traffic scenarios and
  the same-value overlap detector control).
- Existing write-hold and register-margin launchers passed with the passive
  wrapper observation added; production RTL is unchanged.
- Analysis/tool tests: **12 passed**, including rejection of incomplete or
  changed-clock reports and overlap detection independent of data values.
- No new FPGA fit or full DMA rerun was needed for this audit-only change.

Using the pinned simulation image from the timing reports:

```sh
pytest RTL/cocotb/DMA/test_dma.py::test_scsi_turnaround -q
python -m pytest tools -q
python tools/summarize_scsi_turnaround.py sim_build/write_hold_fix_fits sim_build/cocotb_scsi_turnaround_turnaround_cpu --output sim_build/turnaround-screen.json
```

The final command currently returns 1 for the explicitly unrestricted stress
case, not because the address-safe rows failed. Evidence is in
`sim_build/turnaround-audit-final.log`/`.xml`, the `turnaround_events_*.json`
files and VCD in the turnaround simulation directory, and
`sim_build/turnaround-screen.json`. The summary hashes its datasheets, pin/SDC
reports, trace files, load metadata and assumption profile.

## Next steps and conditional fix plan

1. Establish the motherboard-facing CPU contract, especially address hold and
   read-data setup versus DSACK. Check the actual WD A0 routing and accelerator
   bridge behavior; do not infer it from CPU core frequency.
2. Obtain a WD high-Z bound for the installed revision, or measure it. Then
   replace the release assumption and rerun this screen.
3. Extend ownership checks to DMA-to-register handover, direction changes and
   reset. These paths are not covered by the register-only sweep.
4. If a supported contract and measured release bound demonstrate insufficient
   margin, consider an explicit read-to-write quiet interval before enabling
   the FPGA driver. Keep valid write-data capture/setup intact and avoid adding
   delay to unrelated DMA cycles. Test the contract first, then make the smallest
   RTL change and repeat fits/full regression. No such fix is implemented here.

The 66 unconstrained inputs and 62 outputs, reset/CDC and physical board
qualification remain open. This audit must not be used as a timing-closure claim.
