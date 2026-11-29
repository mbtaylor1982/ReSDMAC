# Timing closure progress — 29 November 2026

Latest follow-up: [retained-write fix](WRITE_HOLD_FIX_RESULTS.md) passes the
current conditional SCSI screen with the conservative master contract. The
[earlier audit](WRITE_HOLD_AUDIT.md) records why the change was needed.

Work resumed from committed checkpoint `eca5672`. These results cover the local
RTL changes described below; they do not establish complete timing closure.
Hardware scope and retest priorities are in
[ACCELERATOR_COMPATIBILITY.md](ACCELERATOR_COMPATIBILITY.md).

The first checkpoint is recorded below. The subsequent
[select setup and DMA capture step](#select-setup-and-dma-capture-step)
supersedes its remaining select-ordering and DMA setup failures.

## Failures reproduced and fixed

The checkpoint passed eight ideal WD register tests but failed six of sixteen
board-delay tests. The register-read capture window was too short once WD access
and return-path delay were combined. An extra SCSI state delays acknowledgement
and first capture by one 40 ns motherboard cycle. The modeled capture window
increases from 200 to 240 ns and the read pulse from 240 to 280 ns.

New tests then held the CPU cycle open after acknowledgement. Twelve of thirty-six
register cases failed: the receive latch kept sampling after the WD released its
data, replacing the expected byte with the floating-bus value. A per-cycle capture
flag now retains the first acknowledged byte until S2CPU ends the transaction.

These changes preserve register addresses and software-visible flush/stop
semantics. Both existing OS protocol models remain in regression. Register reads
gain 40 ns latency; the DMA byte sequencer is unchanged. No throughput improvement
or named accelerator fix is claimed.

The new grant timing also exposed a testbench race: its 5 ns monitor sometimes
checked the grant after it had legally been withdrawn following ownership.
Acquisition/release assertions now run on the ownership edges, while continuous
exclusivity checks remain. This changes observation timing, not the arbitration
requirements.

## Verification

- Focused tests: nine pytest launchers passed, covering 96 cocotb cases (eight
  original register, sixteen delayed register, thirty-six CPU variation register,
  and thirty-six CPU/bus variation DMA cases).
- Analysis/tool unit tests: seven passed, including directional uncertainty,
  missing/duplicate report rejection and endpoint clock parsing.
- Full regression: **37 pytest tests passed, zero failures or skips**, in
  1288.52 seconds. This includes all 354 original DMA cases, the WD timing and
  new accelerator-variation suites, legacy FIFO/register/bus/top-level tests,
  and seven tool tests. Cocotb cases are nested inside pytest launchers; the
  pytest total is not the number of simulated transfers.
- Fresh Quartus builds completed for all three supported FPGA sizes. Each build
  was made in an isolated directory from current working-tree source contents.

| FPGA | Minimum reported internal slack (ns) | Unconstrained inputs / outputs |
| --- | ---: | ---: |
| 10M02SCU169C8G | 0.152 | 66 / 62 |
| 10M04SCU169C8G | 0.150 | 66 / 62 |
| 10M16SCU169C8G | 0.152 | 66 / 62 |

Positive internal slack is not external-interface sign-off.

## Loaded SCSI screening

All three final fits were re-analyzed at 10, 30 and 60 pF using advanced I/O
timing, explicit far-end capacitance and fresh delay annotation. The earlier
checkpoint reruns were also completed with the required load metadata. This
avoids the earlier ineffective OUTPUT_PIN_LOAD-only experiment.

The existing provisional profile uses 10–30 pF for base and 10–60 pF for stress.
The following are worst margins across reported corners in ns, including the
profile allowances. These are conditional calculations, not measured board
limits. The analyzer now requires an explicit RTL event model on its CLI.

| FPGA | Scenario | Register read setup | DMA read setup | Select assertion ordering |
| --- | --- | ---: | ---: | ---: |
| 10M02 | Base | 32.284 | 11.041 | -1.633 |
| 10M02 | Stress | 18.719 | -2.524 | -10.197 |
| 10M04 | Base | 32.506 | 10.892 | -1.257 |
| 10M04 | Stress | 18.941 | -2.673 | -9.822 |
| 10M16 | Base | 32.330 | 11.482 | -1.742 |
| 10M16 | Stress | 18.765 | -2.083 | -10.307 |

Register-read setup is now positive in both envelopes. Select ordering remains
negative, and stress DMA setup remains negative. The preliminary write-event
model also reports negative stress register-write hold margins; its CPU data-hold
and output-enable assumptions still need auditing before those values are used
to select an RTL fix. Read gating, turnaround, reset and asynchronous inputs
remain separate checks.

## Reproduction and retained evidence

Local generated evidence is under ignored `sim_build/`:

Toolchain: Quartus 22.1std.2 Lite image
`mbtaylor1982/quartus@sha256:e3cb7a145e00a8c362e4bd42a2254807f446f074a0af63aaac6ccc49d9781ab4`;
simulation image
`mbtaylor1982/cocotb-iverilog@sha256:b62699a09a7e76ff80cf69932f222395886d661247f63b6a82285df22804cca6`.

- `timing-resume-before.log`: checkpoint failure reproduction.
- `timing-resume-focused.log`: intermediate fix and new retention/race failures.
- `timing-resume-focused-fixed.log`: passing focused regression.
- `timing-resume-full.log` and `.xml`: full regression.
- `timing_resume_final_fits/<device>/inputs.json`: source hashes for final fits.
- The same device directory contains `build.log`, `load-<pF>.log`, fitted Quartus
  reports, `loads/<pF>/` diagnostics and `base-screen.json` / `stress-screen.json`.
  Screening JSON records report hashes, assumption-profile hash and event model.

Use the pinned simulation image from the workflow to run:

```sh
pytest RTL/cocotb tools -q --junitxml=sim_build/timing-resume-full.xml
```

Run the screen for each final device directory, for example:

```sh
python tools/check_scsi_interface.py sim_build/timing_resume_final_fits/10M04SCU169C8G/loads --scenario stress --event-model extended-register-read --output sim_build/10m04-stress.json
```

The screen should currently exit nonzero because unresolved margins are negative.
`check_timing.py --signoff` must likewise reject the incomplete I/O coverage.

## Next implementation step

Coordinate select assertion, strobe assertion and DMA capture timing. Delaying
the strobe alone consumes the already limited DMA read setup window. First extend
the functional model to check the proposed event ordering and write/turnaround
boundaries, then fit and repeat the loaded screen. Follow this with CPU-side
I/O constraints and reset/CDC review. Physical motherboard and accelerator tests
remain necessary before declaring compatibility or timing closure.

## Select setup and DMA capture step

The next step reproduced the remaining failures with separate ordering and data
tests. A 25 ns nominal select-setup guard failed against the old 10 ns separation.
A separate test retained the original 5 ns guard but delayed DMA read data by
45 ns beyond the WD's 70 ns access time; payload checks failed. Keeping these
cases separate prevents an ordering assertion from hiding a data-capture error.
The 45 ns allowance is a conservative sensitivity value (20 ns board round trip
plus 25 ns fitted-path/reserve allowance), not a measured device specification.

The sequencer now asserts select one full clock before starting each register
or DMA strobe. Nominal select setup increases from 10 to 50 ns. DMA reads also
gain a further active read cycle; final capture moves from 110 to 150 ns after
strobe assertion, and the pulse increases from 120 to 160 ns. Pointer advancement
remains after final capture. The existing register-read retention fix remains.

Nominal DMA-read events, relative to select assertion (ns):

| Event | Before this step | After this step |
| --- | ---: | ---: |
| DACK asserts | 0 | 0 |
| Socket read strobe asserts | 10 | 50 |
| Final FIFO capture | 120 | 200 |
| Socket read strobe releases | 130 | 210 |
| DACK releases | 160 | 240 |

Thus the select-setup increase does not consume the read-data window: capture
also moves later, leaving an additional 40 ns for the returned data.

The original phased strobe registers, 30 ns nominal select release separation
(70 ns for register writes), and DMA write pulse width are unchanged. Checking
the generated VCD confirmed all 132 read strobes in one four-case margin suite
have the modeled 150 ns capture window and 10 ns capture-to-strobe-release gap.

### Cost and compatibility

Relative to the first checkpoint above, DMA read sequencing adds 80 ns per byte
handshake and DMA writes add 40 ns. Register accesses add 40 ns of select setup.
These are sequencer costs, not measured disk-throughput losses. Device request
timing, memory waits, bus contention and software can dominate actual transfers.
Both software protocol models retain the same register, flush and stop behavior.
No claim of a named accelerator fix follows from these simulations.

### Fitted results

Fresh builds and 10/30/60 pF diagnostic runs completed for all three devices.
The analyzer's explicit event model is now `select-setup-dma-read`; older models
remain available for saved reports. All figures below are ns and are worst-case
screening margins under the existing provisional stress assumptions.

| FPGA | Internal slack | Select assertion | Select release | DMA read setup | Register read setup | Preliminary register write hold |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10M02 | 0.153 | 28.026 | 13.040 | 38.775 | 19.858 | -3.240 |
| 10M04 | 0.144 | 30.153 | 11.905 | 36.870 | 19.706 | -2.374 |
| 10M16 | 0.145 | 29.159 | 11.570 | 37.691 | 19.048 | -4.011 |

Select ordering and DMA read setup now pass this screening. Register-write hold
still requires auditing before choosing a follow-up fix. Read gating, turnaround, reset/CDC
and the 66 unconstrained inputs / 62 outputs remain open. Consequently the full
interface screening result and sign-off gate must still fail.

A first waveform audit observed 30 ns of nominal data hold on all six writes in
the new register-margin suite. That alone does not validate the screening model's
earliest CPU-data-change assumption across other masters. The next step must
establish the legal earliest CPU release and the transmit-latch/output-enable
events, rather than adding delay solely because the provisional hold row fails.
These observations are saved in `register-write-hold-events.json` beside the
capture-event evidence.

The GitHub build ordering check now selects `--profile select-setup` and requires
25 ns FPGA-only assertion reserve, retaining 20 ns release reserve. A unit test
checks that the older `staged` profile still means 10 ns while the new profile
means 50 ns. This gate is not a substitute for external board constraints.
The older single-load `check_scsi_profile.py` CLI also now requires an explicit
`--event-profile`; use `staged` for historical fits and `select-setup` for these
fits. The combined loaded interface analyzer remains the more complete screen.

### Regression and evidence

- Before the fix: all seven new pytest launchers failed. Read capture cases
  failed payload checks; ordering cases failed at the old 10 ns separation.
- After the fix: all sixteen focused launchers passed (124 cocotb cases), including
  all previously passing delayed-register and accelerator-variation cases.
- Legacy FIFO/register/bus/top-level and tool tests: seventeen pytest tests passed.
- Original DMA and WD timing suites: all twelve launchers passed, covering 354
  original DMA cases and 96 WD timing cases. The three termination shards took
  462.92, 463.09 and 475.57 seconds respectively.
- Total coverage for this step: **45 pytest tests passed, no failures or skips**
  across the disjoint focused, legacy/tool and termination runs. The eight tool
  tests were rerun successfully after the profile CLI update.

Evidence is in `sim_build/scsi-margin-before.log`, `scsi-margin-after.log`,
`scsi-margin-legacy-tools.log`/`.xml`, and the `scsi-margin-<termination>.log`/`.xml`
regression shards. The shards use disjoint simulator build directories.
`sim_build/scsi_margin_fits/<device>/` contains source hashes, fit/load logs,
all loaded reports and `base-screen.json` / `stress-screen.json`.
`sim_build/scsi_margin_fits/capture-events.json` records the checked VCD events.
The only source difference after the fits was newline cleanup on two comment
lines in `SCSI_SM.v`; the fitted RTL logic is unchanged.

Next: verify register-write data hold, gating and bus turnaround against actual
events before changing their sequencing; then address CPU I/O and reset/CDC
constraints. Do not relax the provisional budgets to obtain a passing report.
