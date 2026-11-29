# SCSI delayed-response test results

Follow-up: [29 November timing results](TIMING_RESUME_RESULTS.md) records the
implemented read extension, receive-data retention fix and fresh fitted checks.
The failure results below describe the earlier checkpoint.

Date: 23 November 2026. This extends the
[provisional-profile screening](SCSI_PROFILE_TIMING_RESULTS.md).

**The register-read failure is now reproducible in cocotb.** The working RTL
was not changed in this step. Its eight existing register-timing cases still
pass; the new 16-case suite has ten passes and six failures. An isolated
one-cycle register-read extension passes all 24 cases. That experiment is not
a fully validated or fitted production fix.

## What the tests model

The new `cocotb_wd_board_timing.py` suite reads the canonical assumptions JSON
directly. It exercises both WD register offsets, with 20 ns fast-response
controls and the documented 180 ns maximum register-read access.

Two models are kept separate:

- **Board only:** add outbound and return transport allowances: 10 ns total
  for the base profile and 20 ns for stress. This is a read-response delay
  model; it does not delay every signal or model bus turnaround.
- **Fitted baseline:** additionally project the existing fitted output path
  and input/capture penalty onto the ideal RTL boundary as an equivalent
  response delay. The worst combined penalty across the three saved device
  fits and their operating corners is 12.915 ns. This reproduces the setup
  window calculation; it is not gate-level/SDF simulation or a claim that
  the WD chip itself takes longer than 180 ns.

Neither the engineering reserve nor clock uncertainty is injected as physical
propagation delay. Those remain separate static-analysis obligations. The
100 ps polling resolution can add up to roughly 0.1 ns to observed response
timing; a response at the exact nominal capture boundary is not proof of a
positive setup margin.

The baseline fixture records the profile identity, report hashes and all nine
register-read corner results. A semantic profile hash rejects changed values
while tolerating checkout line-ending differences. Regenerate it with:

```text
python tools/export_scsi_read_baseline.py sim_build/wd_order_builds RTL/cocotb/DMA/timing/read_path_baseline.json
```

The fixture intentionally describes the earlier fit. Future fitted changes
need new analysis; passing this frozen sensitivity test cannot qualify their
electrical timing.

## Results against the working RTL

Each row covers two register offsets and two access times.

| Profile | Model | Fast response: 20 ns | Maximum response: 180 ns |
| --- | --- | ---: | ---: |
| Base | Board only | 2/2 pass | 2/2 pass |
| Base | Fitted baseline | 2/2 pass | 0/2 pass |
| Stress | Board only | 2/2 pass | 0/2 pass |
| Stress | Fitted baseline | 2/2 pass | 0/2 pass |

The failing equivalent response delays from nominal strobe assertion are
202.915 ns (base fitted), 200 ns (stress board only), and 212.915 ns (stress
fitted). The existing nominal register capture separation is 200 ns. Failures
return `00ff00ff` instead of the expected first byte `35` on both CPU byte
lanes: capture occurs before valid response data. The undriven bus pull-ups
make that visible rather than leaving a plausible stale value.

The new tests remain enabled, with no skip or expected-failure marker. The
working-tree full test suite is therefore intentionally red until the
production RTL correction is implemented and validated. Previously documented
354 DMA passes are historical results; this step did not rerun that matrix.

## Isolated one-cycle experiment

In `sim_build/scsi_delay_candidate/`, the register-read sequence was extended
by one 40 ns state. Read enable and chip select remain active through the
later capture, and acknowledgement moves to that later stage. External strobe
phase, DMA sequencing and the working RTL were left unchanged.

The experiment passes **16/16 delayed-response cases and 8/8 original register
cases**. This supports the extra register-read cycle as a candidate correction.
It does not fix the separate select-assertion deficit, establish CPU-side
timing, or replace the full DMA/FIFO regression and three-device rebuild.

## Electrical-model investigation

The supported Quartus assignment is `OUTPUT_PIN_LOAD`, in pF, rather than a
generic ASIC `set_load`. It requires individual output/bidirectional pin names;
wildcard assignments are ignored. Intel also documents that advanced I/O timing
uses a different load mechanism. See [Output Pin Load](https://resources.altera.com/quartushelp/23.4/logicops/logicops/def_output_pin_load.htm).

The installed tool documents `create_timing_netlist -force_dat` as the way to
force delay annotation after changing relevant settings. We tried explicit
10, 30 and 60 pF assignments in an isolated 10M02 fitted project, including
exporting assignments and forcing annotation. The slow-85C `_IOR` diagnostic
arrival remained **8.288 ns** at every load. Datasheet output timings also
remained unchanged in the 10/60 pF comparison. Thus **the load sweep is not yet
validated**; merely accepting the assignment is insufficient. No production
load constraint or pass claim follows from this experiment.

`tools/probe_scsi_environment.tcl` preserves the diagnostic procedure. It must
run in a disposable fitted project copy, with `RESDMAC_ISOLATED_PROBE=1` and
`SCSI_LOAD_PF` set. It writes that copy's QSF, forces delay annotation and
exports pin, datasheet and SDC reports. Production project settings are not
changed by the tests above.

The generated SDC report also exposes uncertainty omitted from the earlier
decomposed read screening. On the inspected 10M02 fit it reports:

| Transfer | Setup uncertainty | Hold uncertainty |
| --- | ---: | ---: |
| SCLK falling to SCLK falling | 0.070 ns | 0.070 ns |
| SCLK falling to CLK90 rising | 0.150 ns | 0.170 ns |
| CLK90 rising to SCLK falling | 0.170 ns | 0.150 ns |

For example, adding the 0.070 ns register-read setup uncertainty changes that
fit's preliminary base shortfall from 5.915 to 5.985 ns. The saved profile's
extra 1 ns uncertainty remains additional. These observations still need to
be integrated into all device/corner comparisons, with the correct edge pair
for each check and no double counting.

## Reproduce and continue

Using the pinned simulator environment, run:

```text
pytest RTL/cocotb/DMA/test_dma.py -q -k "wd_board_timing or wd_register_timing"
```

Current-run artifacts are in `sim_build/scsi_delay_validation/`:
`register-tests.log`, `register-results.xml`, and
`candidate-register-tests.log`. Per-case JSON and waveforms are in the usual
simulator directories. The isolated candidate's JUnit file is
`sim_build/scsi_delay_candidate/sim_build/candidate-register-results.xml`.

The next work is to establish why the saved load assignments do not change
the timing model, incorporate generated uncertainty, and finish read hold,
write setup/hold and bus-turnaround budgets. Only then select the coordinated
strobe-phase/register-capture change. Delaying the strobes alone still reduces
DMA read margin, so its effect must be included before promoting a candidate
to the working RTL.
