# Work handoff — 23 November 2026

## Timing closure: paused at the user's request

Current branch: `stable-update-release`. Timing changes remain local and uncommitted.
Baseline commit: `668fa81175537e572a15b345fcefbdbd4e1e2cba`.
Do not treat current firmware as timing-qualified.

### Completed evidence

- All three devices completed initial 10/30/60 pF diagnostic runs under
  `sim_build/scsi_loaded/<device>/loads/<load>/`.
- Output loading only became effective with advanced I/O timing and explicit
  `BOARD_MODEL_FAR_C` assignments, plus fresh `-force_dat` annotation.
  `OUTPUT_PIN_LOAD` alone did not change the observed timing.
- The final generator adds `load_model.json` to both report directories.
  The 10M02 rerun produced these files for all three loads; verify final logs
  before using the results. Initial 10M04/10M16 reports lack this metadata.
- See `SCSI_DELAY_TEST_RESULTS.md`: six of sixteen new board-delay cases fail
  against current RTL. Existing ideal register cases pass. An isolated extra
  wait-state experiment passed all sixteen cases, but has NOT been promoted.

### Interrupted by usage limits

The automatic approval reviewer reached its usage limit before the final
10M04 and 10M16 Docker reruns could start. This was not a safety rejection.
Their earlier nine-load evidence remains available, but is not a substitute
for rerunning the final reporting script. Do not fabricate missing metadata.

### Resume here

1. Inspect completion logs for the final 10M02 run.
2. Rerun `tools/probe_scsi_environment.tcl` separately for 10M04 and 10M16,
   at 10/30/60 pF, using each disposable project under `sim_build/scsi_loaded`.
   Set `RESDMAC_ISOLATED_PROBE=1`, `SCSI_ADVANCED_IO=ON`,
   `SCSI_BOARD_MODEL=1`, `SCSI_FULL_REPORTS=1`, and `SCSI_LOAD_PF`.
   Never run concurrent Quartus jobs against the same project directory.
3. Validate and test new `scsi_uncertainty.py` and `check_scsi_interface.py`.
   They are unfinished analysis code, not accepted sign-off evidence.
   Audit write-event assumptions, read input gating, output enable and turnaround.
4. `summarize_scsi_data.py` now requires per-corner `_sdc.txt` reports.
   Regenerate old diagnostic reports before rebuilding the frozen read-path
   baseline; older reports lack these files. Do not silently replace fixtures.
5. Finish loaded three-device analysis before choosing a coordinated strobe and
   capture fix. Then run the complete regression and fresh device fits.

Unconstrained external I/O, reset/asynchronous paths, turnaround and physical
hardware validation remain open. The 100 MHz clock proposal remains deferred.

## Current focus: GitHub workflows and utility ADF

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
