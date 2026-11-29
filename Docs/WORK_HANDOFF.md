# Work handoff ? 29 November 2026

## Timing work resumed

Target hardware is A3000/A3000T, including accelerator families also used in
A4000 systems. The motherboard SCSI path of the A4000 is outside scope.
Checkpoint `eca5672` was committed and pushed at the user's request. The changes
made during the resumed work remain local and are not timing-qualified.

See [TIMING_RESUME_RESULTS.md](TIMING_RESUME_RESULTS.md) for reproduction,
measurements and regression results, and
[ACCELERATOR_COMPATIBILITY.md](ACCELERATOR_COMPATIBILITY.md) for hardware scope.

### Completed since the interrupted checkpoint

- Finished missing loaded checkpoint reruns with generated load metadata.
- Reproduced six delayed register-read failures and added one read wait state.
- Added CPU phase/completion and arbitration variation tests; these exposed
  receive-data overwrite after WD release, now fixed with one capture per cycle.
- Corrected the ownership monitor's grant-withdrawal observation race.
- First checkpoint passed the full regression: 37 pytest tests, zero failures/skips, including
  all 354 original DMA cases and the new timing/accelerator cases. Built all
  three FPGA variants with positive reported internal slack.
- Completed the next coordinated select/strobe/DMA capture change: select setup
  is now 50 ns nominal and the DMA capture window is 150 ns. Added independent
  ordering and delayed-data regressions that failed before the fix and now pass.
- Fresh three-device 10/30/60 pF screening is positive for select assertion,
  select release and both read setup paths. Preliminary stress register-write
  hold remains negative. CI ordering now checks the new event model.
- This step passed all 45 pytest tests across disjoint runs: focused tests
  (16 launchers / 124 cocotb cases), legacy/tools (17 tests), and original
  DMA/WD timing (12 launchers / 450 cocotb cases). No failures or skips.

### Resume here

The bounded [write-hold audit](WRITE_HOLD_AUDIT.md) is complete: 12 cocotb cases
show 30 ns hold for documented 68030 completion and 15 ns for the unqualified
fast-master sensitivity. Ten focused pytest tests passed. No RTL was changed
in this audit. The default unqualified screen still fails; the explicit aligned
68030 contract passes the current SCSI rows conditionally, not sign-off.

1. Review the proposed transmit-latch freeze in the audit; read gating, output
   enables and turnaround remain open.
2. Add tests for the remaining write-hold/gating cases, implement the smallest
   justified fix, then rerun regression and loaded fits.
3. Add reviewed CPU interface constraints and reset/asynchronous path checks.
4. Validate on stock A3000/T and accelerator systems using the compatibility plan.

There are still 66 unconstrained inputs and 62 outputs. Positive internal timing
is not closure. The 100 MHz redesign remains deferred. Generated evidence under
`sim_build/` is local and ignored; source hashes accompany the new isolated fits.

## Separate workflow follow-up

The user approved fixing the failed-job rerun artifact mismatch, but timing work
resumed before that fix was implemented. The workflow candidate identifier uses
both `github.run_id` and `github.run_attempt`; rerunning only the ADF job then
looks for attempt-2 firmware while the completed build artifacts are attempt 1.
Use a consistent same-run identity, account for replacement uploads on full
reruns, and fail early if expected firmware artifacts are absent. Keep this
separate from the timing changes. Do not expose credentials from the git remote.

## Historical workflow checkpoint (23 November)

The following records the earlier workflow work; statements about timing being
uncommitted refer to that date and were superseded by checkpoint `eca5672`.

### GitHub workflows and utility ADF

Ensure pushes build all three FPGA variants and run all tests. Assemble a
verified ADF containing same-run firmware, updater and testing utilities.
Keep failing timing tests visible; do not mark an unqualified build as passing.
Updater: https://github.com/mbtaylor1982/ReSDMAC_Update_Tool
Device test: https://github.com/cdhooper/amiga_devtest

Local workflow implementation and validation are recorded in
[WORKFLOW_ADF_STATUS.md](WORKFLOW_ADF_STATUS.md). At the user's request, this
retains the original release-download and direct `xdftool` approach. The proposed
new Python build layer was removed and the existing local packager restored.
Workflow, Renovate and ADF changes were committed as `2f78565` and pushed to
`stable-update-release` on 23 November 2026. The existing documentation merge
`3478e18` was included with explicit user approval. All timing work remains local,
including the SCSI ordering-check step in `.github/workflows/build.yml`.
Next external checks: authenticated updater asset download in Actions, Renovate
App repository access, and the first hosted run. The six experimental timing failures remain in the held local tests; they are
not part of the pushed workflow-only commit, which runs the committed regression. Local validation disks use synthetic firmware and
must not be used for flashing.

For future interruptions, record the last completed checks, exact blocked
command or job, remaining verification and next action here before switching
tasks. Ignored `sim_build` evidence is local and must be regenerated elsewhere.
