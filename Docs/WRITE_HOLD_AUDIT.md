# Register-write hold audit — 29 November 2026

Follow-up: [retained-write implementation and results](WRITE_HOLD_FIX_RESULTS.md).
The audit below records the behavior before that fix.

## Outcome

The negative register-write hold row is conservative for an aligned 25 MHz
MC68030, but remains relevant to an unqualified master's earlier completion.
No RTL was changed in this audit. The default screening contract remains
`unqualified`; no assumption or reserve was relaxed globally.

The new focused suite passed twelve cocotb cases (36 writes): both WD offsets,
three launch phases and two completion models. All 18 writes using the 68030
completion contract retained data for 30 ns after WE release. All 18 deliberately
fast-master writes retained it for 15 ns. The fast model is **not** claimed to
describe a compliant 68030 or any named accelerator.

## Source requirements and event audit

Primary sources are the repository's [MC68030 user manual](MC68030UM.pdf),
section 7.3.2, printed page 7-42, and [electrical specifications](MC68030EC.pdf),
PDF pages 8–10. The relevant 25 MHz requirements are:

- DSACK is recognized at a falling clock edge with at least 2 ns setup (#47A).
- An asynchronous write terminates one clock after that recognition. AS and DS
  negate in state S5; falling-clock-to-negation can be 0 ns (#12).
- Write data remains valid at least **7 ns after AS/DS negation (#25)**.
  The 0 ns data-in hold requirement (#29) concerns reads, not CPU write data.

The test uses the earliest electrical release bounds and poisons the CPU bus
with the complement of the written byte, instead of relying on pull-ups. The
fast sensitivity case releases AS/DS and changes data 2 ns after DSACK assertion,
without the 68030 clocked completion sequence.

The following nominal times are relative to internal register-write assertion,
after the separate select-setup cycle:

| Event | Time (ns) |
| --- | ---: |
| SDMAC asserts DSACK / internal WE releases | 160 |
| Socket WE releases; aligned CPU can recognize DSACK | 170 |
| TX latch edge assumed by the unqualified model | 185 |
| CPU-to-SCSI output gate becomes inactive | 200 |
| Earliest 68030 AS/DS release | 210 |
| Earliest 68030 write-data change | 217 |
| First TX latch edge after that change | 225 |

Thus the +185 ns TX-change assumption is not reachable through documented
68030 completion under the aligned-clock contract. Output gating at +200 ns
limits nominal hold to 30 ns instead. The fast-master test can change the TX
latch at +185 ns and reproduces 15 ns hold.

## Conditional fitted screening

`check_scsi_interface.py` now accepts `--cpu-write-contract mc68030-25mhz`.
That contract changes only the register TX-change event from +185 to +225 ns;
DMA timing, fitted reports, loading, routing allowances and reserve are unchanged.
The existing fitted reports were reused because the RTL did not change.

| FPGA | Unqualified stress hold (ns) | Aligned 68030 stress hold (ns) |
| --- | ---: | ---: |
| 10M02SCU169C8G | -3.240 | 12.174 |
| 10M04SCU169C8G | -2.374 | 12.911 |
| 10M16SCU169C8G | -4.011 | 11.336 |

All currently modeled SCSI rows pass the conditional 68030 screen. This is not
full interface sign-off: CPU clock alignment/skew and I/O constraints are not
qualified, accelerator bridge behavior is unverified, and output-enable
turnaround, reset and CDC checks remain open. The 66 unconstrained inputs and
62 outputs remain. An accelerator's CPU model/core frequency alone does not
establish this motherboard-facing contract.

The fast-master tests check correct written bytes and the device's zero minimum
hold, and record failure to meet the project's 25 ns nominal guard. They do not
turn that sensitivity result into a claimed hardware failure or require future
RTL to preserve today's short hold. The stock-68030 cases enforce the 25 ns guard.

## Validation and reproduction

The focused run passed **10 pytest tests**: one launcher containing twelve
cocotb cases plus nine tool tests. Existing test defaults and production RTL were
unchanged, so another full simulation/fitting cycle was not required for this audit.

Using the pinned simulation image already documented in the timing report:

```sh
pytest RTL/cocotb/DMA/test_dma.py::test_write_hold_audit tools -q --junitxml=sim_build/write-hold-audit.xml
```

Example conditional analysis:

```sh
python tools/check_scsi_interface.py sim_build/scsi_margin_fits/10M04SCU169C8G/loads --scenario stress --event-model select-setup-dma-read --cpu-write-contract mc68030-25mhz --output sim_build/write-hold-68030.json
```

Omit `--cpu-write-contract` to retain the conservative unqualified result.
Evidence: `sim_build/write-hold-audit.log`/`.xml`,
`sim_build/cocotb_write_hold_audit_write_hold_cpu/write_hold_events_*.json`,
the associated `dma.vcd`, and each fitted device directory's
`write-hold-audit-{unqualified,mc68030-25mhz}.json`.

## Recommended next implementation

For broad accelerator tolerance, retain the conservative master contract and
make transmitted register data independent of early CPU completion:

1. Add a focused requirement that the fast-master case also retains the project's
   nominal hold reserve.
2. Consider freezing the register transmit latch after SCSI acknowledgement
   while CPU2S remains active. The existing LS2CPU acknowledgement signal is a
   possible enable condition; verify its phase relationship before using it.
   Preserve normal FIFO-to-SCSI latch operation and output-enable release.
3. Check that valid write data is captured before freezing, and test earliest
   completion, both offsets, successive differing bytes and read/write turnaround.
4. Run fresh three-device fits and loaded screens, then the full regression.

This is a proposed fix, not implemented or qualified. It may recover the missing
hold reserve without adding another bus wait state; fitted enable timing and
turnaround must be checked before making that claim.
