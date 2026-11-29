# SCSI timing against the provisional A3000 profile

Date: 2026-11-22. Status: **two budget failures identified; interface timing is not closed**.

Follow-up: [delayed-response tests, 23 November](SCSI_DELAY_TEST_RESULTS.md)
reproduce the register-read failure and test an isolated one-cycle correction.
They also identify load-model and generated-uncertainty work still required.

This analysis applies the saved assumptions to the existing `wd_order_builds`
fits for all three supported FPGA devices. It does not modify RTL, production
SDC, the assumptions, or the existing CI gate. The new profile checker is a
separate failing check until the implementation meets its budget.

Profile: `Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json`.
SHA-256: `f73484a8e6563d75d8f626be52c00289104e692d5a0daa7a4c907560c629176b`.
Toolchain: repository-pinned Quartus Prime 22.1std.2, existing fitted databases.
The JSON results record the profile hash and report hashes for reproducibility.

## Select/strobe ordering

The base profile requires 8 ns of FPGA pin ordering headroom:

`WD requirement 0 + external path mismatch 5 + extra uncertainty 1 + residual margin 2`.

The external mismatch is the sum of each one-way delay range's width, not a
round trip. The asynchronous WD interface does not use the CPU clock-offset
assumption in this comparison. The stress profile requires 15 ns.

Worst results across the three operating corners and four select/strobe pairs:

| Device | Base assertion slack | Base release slack | Stress assertion slack | Stress release slack |
| --- | ---: | ---: | ---: | ---: |
| 10M02SCU169C8G | -0.742 ns | +22.375 ns | -7.742 ns | +15.375 ns |
| 10M04SCU169C8G | -0.963 ns | +21.920 ns | -7.963 ns | +14.920 ns |
| 10M16SCU169C8G | -0.952 ns | +21.804 ns | -7.952 ns | +14.804 ns |

All three devices fail the base assertion budget. These values include the
required residual margin; do not subtract that margin again. The older 5 ns
assertion guard passes these fits but does not meet the saved profile.

## Read-capture setup screening

New fitted reports cover all eight register-read capture registers and all 256
FIFO storage bits. Transmit and output-gating paths are also extracted, but
their setup/hold and bus-turnaround interpretation is not yet complete.

The existing waveform gives 200 ns from nominal external register-read strobe
launch to first register-data capture, and 110 ns for the final DMA byte capture.
The report generator uses artificial 100 ns max-delay bounds solely to expose
paths. Its printed positive slack is **not** an interface timing pass.

For each read group and operating corner, the screening calculation is:

```text
input credit = diagnostic required time - 100 ns - input data arrival time
screening slack = nominal capture separation + worst input credit
                  - fitted strobe launch-to-pin time
                  - WD maximum read access
                  - maximum external round-trip delay
                  - extra uncertainty - required residual margin
```

This retains destination clock insertion and the register setup requirement.
The base round-trip budget is 10 ns; the stress budget is 20 ns. WD access is
180 ns for register reads and 70 ns for DMA reads.

| Device | Base register read | Base DMA read | Stress register read | Stress DMA read |
| --- | ---: | ---: | ---: | ---: |
| 10M02SCU169C8G | -5.915 ns | +12.873 ns | -17.915 ns | +0.873 ns |
| 10M04SCU169C8G | -4.338 ns | +14.245 ns | -16.338 ns | +2.245 ns |
| 10M16SCU169C8G | -5.568 ns | +12.816 ns | -17.568 ns | +0.816 ns |

Register-read setup fails even this preliminary calculation. The existing
ideal-interface cocotb passes do not contradict this result: they do not model
the fitted FPGA paths plus these external delays. Positive DMA results are
screening results only, especially the small stress margin.

## Limits of this analysis

- The fitted reports retain the existing project's electrical model. The saved
  10–30 pF base load range and input slew range have not been validated against
  that model or applied as a demonstrated load sweep.
- Intel's [SDC and TimeQuest API reference](https://cdrdv2-public.intel.com/655074/mnl_sdctmq.pdf)
  documents that `set_input_transition` does not change normal TimeQuest
  calculations. The pinned installation also rejects `help -cmd set_load` as an
  unsupported command. Do not assume generic ASIC SDC load/slew commands model
  this FPGA interface; establish the supported Quartus/board electrical flow.
- Diagnostic max-delay comparisons do not establish complete derived PLL
  uncertainty coverage. Additional relative clock uncertainty must be audited
  before a positive screening result becomes a closure claim.
- Read hold, write setup/hold, bus enable/disable, turnaround, reset overrides,
  address selection, and asynchronous request handling remain outside these
  numerical pass/fail results. Output-gating reports are not by themselves a
  proof of both high-impedance transition directions.
- Production coverage remains 66 unconstrained inputs and 62 outputs. This
  analysis does not reduce those counts or claim complete board timing closure.

## Reproduce

From a fitted Quartus project directory, run:

```text
quartus_sta -t /work/tools/report_scsi_pins.tcl
quartus_sta -t /work/tools/report_scsi_data.tcl
```

From the repository root, using the 10M02 fit as an example:

```text
python tools/check_scsi_profile.py sim_build/wd_order_builds/10M02SCU169C8G/Quartus/scsi_pin_reports --assumptions Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json --event-profile staged --output sim_build/scsi_profile_analysis/10m02-order.json
python tools/summarize_scsi_data.py sim_build/wd_order_builds/10M02SCU169C8G/Quartus --assumptions Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json --output sim_build/scsi_profile_analysis/10m02-data.json
```

Add `--scenario stress` to evaluate the stress assumptions. Exit status 1 means
a budget failure; status 2 means invalid or missing analysis inputs. Neither
tool's success constitutes complete interface sign-off.

The current run's six ordering and six data-screening JSON files are under
`sim_build/scsi_profile_analysis/`. Full data reports remain inside each fitted
project's `scsi_data_reports/` directory. These build artifacts are ignored by
Git; this document preserves the results in the repository.

Validation: extracted data paths from all three fitted designs at all three
available operating corners. Checked base/stress budget derivation, expected
failure exit codes, readable JSON, missing-corner rejection and incorrect-unit
rejection. No RTL changed in this step, so RTL simulations were not repeated.

## Next implementation decision

Finish the electrical-model and remaining data-path checks before selecting a
phase change. A falling-CLK90 strobe would nominally change assertion/release
separation from 10/30 ns to 20/20 ns, improving select assertion but removing
10 ns from the current read-capture window. It therefore must not be treated
as an isolated ordering fix.

A candidate paired change is to delay register-read acknowledgement/capture by
one additional 40 ns cycle while retaining the read select/strobe through
capture. The DMA read budget must be reevaluated at the new strobe phase; its
base screening margin would shrink to about 2.8 ns before new placement and
the unresolved electrical/uncertainty effects. Decide whether DMA needs a
further wait state from those results, rather than weakening the profile.

Extend the cocotb peripheral model with strobe transport and return-data delays
to reproduce the register-read failure before changing RTL. Then test the
paired fix against the full DMA, FIFO and register regressions, rebuild all
three devices, and replace the weaker CI ordering check with the saved-profile
check only once the revised fits satisfy it.
