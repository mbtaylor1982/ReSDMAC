# A3000/A3000T accelerator compatibility

Updated 29 November 2026. This is a validation plan, not a compatibility certificate.

## Hardware scope

ReSDMAC targets the A3000 and A3000T. Accelerator families shared with the A4000
are relevant, but the A4000 motherboard SCSI implementation is outside this work.
CPU core frequency must not be used as the ReSDMAC motherboard SCLK frequency.
The current fitted profile is 25 MHz; 16 MHz requires separate qualification.

The public [Commodore local bus slot specification, revision 2.0](https://www.devili.iki.fi/mirrors/haynie/systems/amiga3k/docs/a3kcpu.pdf)
describes primary-master takeover and the requirement for the accelerator to
provide motherboard-compatible arbitration. Buster requests must still be
serviced. Clock-source configuration matters, especially the A3000T clock
replacement provisions. The connector is an unbuffered interface, so loading,
trace length and skew also matter.
The [Buster specification](https://www.devili.iki.fi/mirrors/haynie/chips/buster/docs/buster2.pdf)
provides the complementary arbitration and Zorro protocol context.

## Automated coverage added

The existing DMA harness now varies CPU launch phase (1/8/17 ns), post-acknowledge
completion delay (0/2/8 cycles), arbitration delay (81/1607/5019 ns), memory waits
(0/8/24 cycles), and competing-owner/termination handoff. The original defaults
remain unchanged. Ownership acquisition is checked at the actual DMA-enable
edge: a grant may legally disappear before the next periodic monitor sample.

Thirty-six DMA cases cover both software flush protocols, both directions and
STERM/32-bit DSACK/16-bit DSACK termination. Thirty-six register cases cover both
register offsets, reads/writes and all launch/completion combinations. Read tests
combine 180 ns WD access with a 35 ns equivalent return-path allowance.

These are synthetic sensitivity tests, not cycle-accurate models of individual
accelerators. They do not verify accelerator RAM addressing, cache coherency,
electrical behavior or every legal 68030 timing relationship. In particular, the
1 ns launch case is a stress/default harness setting, not a claimed CPU minimum.

## Hardware retest priorities

| Configuration | Evidence and purpose |
| --- | --- |
| Stock 68030 A3000 and A3000T | Control runs before comparing accelerators |
| CyberStorm Mk2, A3000T | [Issue 15](https://github.com/mbtaylor1982/ReSDMAC/issues/15); retest needed |
| A3660, A3000 | [Issue 20](https://github.com/mbtaylor1982/ReSDMAC/issues/20); retest needed |
| Z3660 | [Issue 17](https://github.com/mbtaylor1982/ReSDMAC/issues/17) concerns an AA3000+; related evidence, not proof for original motherboards |
| TF4060 | [Issue 18 confirmation](https://github.com/mbtaylor1982/ReSDMAC/issues/18#issuecomment-7221326011) reports v1.1 working; preserve this as a regression target |

Issue status was checked on 29 November 2026. No issue is claimed fixed by these
unreleased timing changes. Other accelerator families need their own records.

Record motherboard revision, accelerator/bridge firmware, clock source and
jumpers, measured motherboard SCLK, Ramsey and WD revisions, RAM population,
FPGA device/firmware and OS/driver versions for every run. Exercise buffers in
chip RAM, motherboard fast RAM and accelerator RAM where supported, including
cache behavior and competing bus masters. Compare boot, repeated register
access, short/unaligned transfers, sustained reads/writes and data checksums.

## Next qualification gates

The coordinated select/strobe and DMA capture change now passes the provisional
loaded screen on all three FPGA sizes; see the latest step in
[TIMING_RESUME_RESULTS.md](TIMING_RESUME_RESULTS.md). This is not hardware qualification.

The [retained-write fix](WRITE_HOLD_FIX_RESULTS.md) also passes the current
write-hold screen without assuming stock-68030 completion timing.

1. Audit output enables, read gating and bus turnaround, including reset interactions.
2. Apply reviewable CPU-side min/max I/O constraints using provisional bounds,
   then sweep those bounds. Audit reset and asynchronous handshakes separately.
3. Measure signals at the socket on stock and accelerator systems to replace
   estimates, then rerun fits and functional regressions for each supported profile.

Do not hide real interface paths with broad false-path exceptions. The proposed
100 MHz internal clock redesign remains deferred.
