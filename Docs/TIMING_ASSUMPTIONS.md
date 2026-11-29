# Provisional A3000 timing assumptions

Created 2026-11-22. Profile: `a3000_25mhz_provisional_v1`.

The first fitted evaluation is recorded in
[SCSI_PROFILE_TIMING_RESULTS.md](SCSI_PROFILE_TIMING_RESULTS.md). It identifies
select-assertion and register-read setup budget failures on all three devices.

The canonical values are in
[`Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json`](../Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json).
This file is saved for future constraints and simulation work. It is **not
loaded by the production SDC**, and saving it does not change firmware behavior
or establish hardware timing closure.

The user authorized selecting educated estimates where documentation is missing.
The resulting base profile is deliberately broad, but its estimates are not
proven worst-case bounds. Every estimate is marked low-confidence and has its
own event reference and rationale. Documented limits are marked separately;
they apply only to the named component and electrical conditions.

## Scope and evidence

Use a 25 MHz, 40 ns, nominal 50% SCLK, the 25 MHz MC68030 electrical column,
WD33C93A, and the repository adapter topology. TC514402-80 is the example
static-column memory part. Do not substitute arbitrary 80 ns RAM without
checking column access, write recovery, hold and output-disable specifications.
Keep Ramsey -04/-07 functional differences. External part scope is 0-70 C and
4.5-5.5 V, subject to each datasheet; FPGA timing still uses the fitted device
corners. This is not a qualification for 16 MHz, accelerators, other WD variants,
Chip RAM or expansion targets.

CPU, WD and example DRAM values come from the sources already reviewed in
[the research plan](TIMING_CLOSURE_PLAN.md). Active-buffer and adapter estimates
are informed by [TI SN74F245](https://www.ti.com/lit/ds/symlink/sn74f245.pdf) and
[TI SN74CBTD16210](https://www.ti.com/lit/ds/symlink/sn74cbtd16210.pdf), plus the
repository schematics. Their published values do not prove the installed-board
bounds. In particular, the switch's ideal-source RC propagation figure is not
a complete adapter delay budget.

## Selected estimates

All table entries are estimates, including the receiver-contract surrogates.
Ranges are minimum to maximum; equal endpoints denote a chosen requirement or
reserve, not a measured constant. `stress` is a sensitivity experiment: it may
exceed valid device operation and must not be advertised as a supported machine.

| Parameter key | Base | Stress | Unit |
|---|---:|---:|---|
| `adapter_incremental_delay` | 0 to 2 | 0 to 4 | ns |
| `scsi_motherboard_delay` | 0 to 3 | 0 to 6 | ns |
| `cpu_motherboard_delay` | 0 to 5 | 0 to 8 | ns |
| `dram_interconnect_delay` | 0 to 5 | 0 to 8 | ns |
| `external_clock_offset` | -2 to 2 | -4 to 4 | ns |
| `extra_edge_uncertainty` | 0 to 1 | 0 to 2 | ns |
| `remaining_margin` | 2 | 3 | ns |
| `cpu_input_slew` | 0.5 to 5 | 0.5 to 10 | ns |
| `scsi_input_slew` | 0.5 to 5 | 0.5 to 10 | ns |
| `cpu_output_load` | 10 to 50 | 10 to 100 | pF |
| `scsi_output_load` | 10 to 30 | 10 to 60 | pF |
| `f245_data_delay` | 0 to 8 | 0 to 12 | ns |
| `f245_enable_delay` | 0 to 15 | 0 to 20 | ns |
| `f245_disable_delay` | 0 to 15 | 0 to 20 | ns |
| `ramsey_clock_to_control` | 0 to 20 | 0 to 30 | ns |
| `ramsey_input_setup` | 5 | 10 | ns |
| `ramsey_input_hold` | 8 | 12 | ns |
| `gary_decode_delay` | 0 to 30 | 0 to 40 | ns |
| `bus_ack_release` | 0 to 40 | 0 to 60 | ns |
| `memory_read_setup` | 2 | 0 | ns |
| `memory_sync_read_hold` | 8 | 0 | ns |
| `memory_async_read_hold` | 0 | 0 | ns |
| `memory_async_ack_to_data` | 0 to 28 | 0 to 40 | ns |
| `open_drain_release` | 0 to 30 | 0 to 120 | ns |
| `interrupt_transistor_delay` | 0 to 20 | 0 to 40 | ns |
| `bus_turnaround_deadtime` | 10 | 20 | ns |
| `cpu_write_data_earliest_change` | 0 | 0 | ns |

The JSON carries the exact event reference for each entry. For example, Ramsey
clock-to-control starts at the appropriate edge in its timing diagram, not
necessarily the edge on which SDMAC begins the access. Static clock offset is
signed: external CPU/controller clock arrival minus FPGA SCLK arrival.

Use the maximum slew/load for initial late-path analysis and sweep the minimum
for hold/turnaround. Slew and load configure the FPGA timing model; they are not
extra propagation terms to add blindly. The open-drain release estimate is a
separate RC model, not an ordinary push-pull edge. Its base 30 ns assumes roughly
1 kohm / 50 pF / 5 V / 2 V threshold; its stress 120 ns assumes 2.2 kohm / 100 pF.
These are hypotheses about missing component/loading information, not measured
pull-up values. Add active transistor delay only on nets that actually use it.

## Derived budgets and accounting rules

For the base profile:

- FPGA pin to WD pin, one direction: adapter 0-2 ns + motherboard 0-3 ns =
  **0-5 ns**. Both outgoing and returning legs therefore contribute up to
  **10 ns** to a WD read round trip, excluding chip access and FPGA timing.
- FPGA pin to CPU/controller pin: adapter 0-2 ns + motherboard 0-5 ns =
  **0-7 ns**. Add active buffer/decode propagation only where the schematic has it.
- Two SCSI paths each ranging 0-5 ns can differ by **5 ns**, not 10 ns.
  Do not add this pairwise skew again after already combining those path extrema.
- Base extra relative-edge uncertainty is **1 ns**, beyond Quartus-derived
  uncertainty. The desired residual safety margin is **2 ns**. Apply each once
  to an inequality; do not duplicate source jitter in both latency and uncertainty.
- Stress one-way SCSI and CPU paths become **0-10 ns** and **0-12 ns**.
  Stress jitter/uncertainty and safety margin become 2 ns and 3 ns.

For a SCSI read, start from the fitted output edge, add the outgoing external
path and 70 ns DMA / 180 ns register access, then the returning external path
and FPGA input/capture timing. For hold, use earliest invalidation and minimum
path delays. For writes, compare data and WE arrival at the WD pins, using
25 ns DMA / 70 ns register setup and the appropriate hold requirement.

For CPU outputs driving SDMAC, use the selected CPU edge, clock-to-output,
signed clock offset and external path delay. Do not use these same source
values for memory driving the bus during DMA. The CPU write-data zero minimum
in this profile is an explicitly provisional early-change bound, not a claimed
manufacturer minimum.

For Ramsey memory, choose one of two models:

1. **Component model:** cycle-diagram launch edges + estimated controller delay
   + the applicable DRAM access/recovery bounds + buffer data/enable delay
   + passive paths. Read-valid time is the maximum of the applicable access
   conditions, not the sum of RAS/CS/address/OE access times. Data and enable
   paths through a buffer also combine as a maximum where appropriate.
2. **Endpoint-contract model:** use the provisional data/ack window at its named
   endpoint and transport it to the FPGA. These assumptions are inferred from
   CPU bus requirements, not a Ramsey timing guarantee. Synchronous and
   asynchronous cycles have different reference events.

Do not add component access delays to the already complete endpoint contract.
The asynchronous ack-to-data allowance is conditional on CPU protocol rules;
it is not permission to sample data immediately when DSACK arrives. The base
ack-release window includes the target's open-drain rise; do not add another
copy of the RC release estimate to that endpoint window.

## Immediate consequence for the current design

The worst reported FPGA-side select assertion margin is 7.037 ns. Subtracting
the provisional 5 ns external path mismatch and 1 ns extra uncertainty leaves
**1.037 ns**, below the chosen **2 ns** remaining-margin target by **0.963 ns**.
Equivalently, this profile requires 8 ns FPGA-side ordering headroom.
The existing 5 ns assertion-reserve build gate is therefore **not yet a gate
for closure against this new profile**. Its criteria have not been silently
changed as part of saving assumptions.

The worst reported release margin, 29.804 ns, would leave 23.804 ns after the
same mismatch and uncertainty deductions. These calculations only assess the
ordering budget; they do not establish data-path timing or complete sign-off.
We deliberately retain the assertion shortfall instead of lowering an estimate
to make the report green. Future work should determine tolerated external skew,
improve the design if necessary, or replace the estimate with better evidence.

## Signals that must not receive invented synchronous delays

DREQ, interrupt, grant, reset and applicable bus-error paths need classification
by their actual synchronization/handshake logic. Arbitration can take an
unbounded number of cycles: there is no fixed maximum grant-latency assumption.
The JSON includes grant-delay and reset-phase test values only as stimulus
coverage. They are not setup/hold specifications and do not authorize broad
false paths. DSACK, STERM and shared BGACK require role-specific protocol views.
Unused inputs/straps still require a connectivity audit before exemption.

## Using and revising the profile

Load it with Python's standard `json` module. Select `base` or `stress` for
estimates; documented entries expose `kind` (`minimum`/`maximum`), `value` and
source identifiers. Consumers must respect `reference_event`, units and scope;
this is input to a future constraint generator, not executable SDC.

Before promoting assumptions into production constraints:

1. Map every used port and bus role to its reference event and budget terms.
2. Check setup, hold, pulse, turnaround and reset/CDC obligations separately.
3. Run the base profile, then sweep stress values and report failure thresholds.
4. Record the exact profile ID and values with each timing report.
5. Keep estimates visible in release claims; replace or version them when
   component identification, measurements or better documentation arrive.

No RTL or active SDC changes accompany this profile. Existing fitted and
simulation results remain evidence for their original conditions only.
