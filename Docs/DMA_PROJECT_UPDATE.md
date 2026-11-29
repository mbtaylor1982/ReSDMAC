# ReSDMAC update: tracking down the DMA flush bugs

The latest update on `stable-update-release` is a fairly big step towards getting DMA into a state we can trust. Commit `668fa81175537e572a15b345fcefbdbd4e1e2cba`, dated 21 November 2026 and now on origin, fixes two problems around the end of a transfer: writing past the destination buffer, and telling software a flush had finished before the last bytes had reached memory.

The result is **354 passing DMA scenarios, all 12 existing regressions still passing, and successful builds for all three supported FPGA variants**. There is still hardware qualification to do, but we now have much better evidence for the fixes—and a much better way of catching these problems if they come back.

**Jump to:**

- [The test harness](#building-a-realistic-dma-test-harness)
- [The buffer overrun](#bug-one-three-bytes-in-36-bytes-written)
- [Premature FIFO-empty reporting](#bug-two-reporting-fifo-empty-before-the-transfer-finishes)
- [The RTL fixes](#the-rtl-fixes-and-os-compatibility)
- [Test results](#results-all-354-dma-scenarios-pass)
- [Regression protection](#keeping-these-bugs-from-coming-back)
- [Hardware validation](#what-still-needs-hardware-validation)
- [Potential GitHub issue fixes](#which-github-issues-might-benefit)
- [Next steps](#next-steps-on-real-hardware)
- [Technical reports](#technical-reports-and-reproduction-details)

## Building a realistic DMA test harness

The starting point was a gap in our testing. The existing component and smoke tests passed, but they didn't give us enough coverage of a complete transfer through the SDMAC socket. A FIFO can behave correctly on its own while the state machine around it makes the wrong decision about when to drain it, retire an entry or release the bus.

So the first job was to build a more realistic cocotb DMA harness. Instead of forcing internal state-machine signals, it drives the external pins and models the surrounding motherboard at transaction level: CPU register accesses, Super Buster's secondary arbitration interface, Ramsey's address counter, memory responses and the WD controller's byte handshakes.

```mermaid
flowchart TB
    CPU["CPU / software model"] -->|"Register accesses: setup, FLUSH, poll, STOP"| SDMAC
    CPU <-->|"Primary bus ownership"| BUSTER["Super Buster arbitration model"]
    BUSTER <-->|"Secondary request / grant: SBR / SBG"| SDMAC
    subgraph DUT["ReSDMAC RTL under test"]
        SDMAC["Registers and DMA sequencers"]
        FIFO["32-byte FIFO: complete entries + partial tail"]
        SDMAC --- FIFO
    end
    WD["WD controller byte-handshake model"] <-->|"Bytes + DREQ / DACK / IOR / IOW"| FIFO
    FIFO <-->|"Payload data"| MEM["Memory responder"]
    SDMAC <-->|"AS / DS / RW; STERM or DSACK"| MEM
    SDMAC -->|"DMAEN / cycle control"| RAMSEY["Ramsey ACR model"]
    RAMSEY -->|"DMA addresses"| MEM
    MEM -.->|"Observed writes and address progression"| CHECK["Scoreboard: payload, bounds and completion"]
    WD -.->|"Observed byte handshakes"| CHECK
```

*Functional view of the test harness, not a wiring schematic. The WD and memory interfaces reach the FIFO through the RTL datapaths; the harness drives socket pins, not the FIFO directly. Ramsey supplies DMA addresses, Buster handles arbitration, and the scoreboard checks what actually crossed the interfaces.*

That motherboard detail matters. SDMAC requests the bus through Buster's secondary SBR/SBG channel. Receiving a grant doesn't mean it can immediately start driving: the previous owner and its outstanding bus cycle still have to clear. The tests exercise delayed grants and early grants while the old transaction is still active, with checks for ownership and bus contention.

Ramsey needed equally careful treatment. Its ACR is a 32-bit address register, but its physical data port is only eight bits wide, on D[31:24]. A CPU longword access therefore becomes four byte-port bus cycles. On the final cycle, address bit A1 appears on D25, which means the existing RTL's D25 snoop was correct. Correcting the test model here was essential; changing working RTL to satisfy an inaccurate model would have created a new problem.

The harness also handles the different memory responses: synchronous STERM, 32-bit DSACK and 16-bit DSACK. The last of those is particularly useful because a longword transfer has to survive two separate word cycles, including any wait states between them.

## Bug one: three bytes in, 36 bytes written

The first complete run gave us **165 passes and 21 failures out of 186 scenarios**. Every failure was in the SCSI-to-memory direction, and they all involved flushing a three-byte tail.

The smallest example made the problem very clear. The peripheral supplied three bytes. We expected four bytes to be written to memory, allowing the final padding byte required by the word-sized flush. Instead, the design wrote **36 bytes**.

The first three bytes were correct. A test that only compared the requested payload would have passed. It was the check on the *entire destination write span* that caught the extra 32 bytes overwriting memory beyond the buffer.

![Before the fix, three correct payload bytes and a padding byte were followed by 32 unwanted bytes. After the fix, memory beyond the four-byte allowed span is untouched.](Images/dma-update/destination-footprint.svg)

*The padding byte is permitted; the following 32 bytes are not. This is why the test checks the whole write footprint as well as the payload.*

Looking at the waveform showed the FIFO occupancy changing from zero to eight when the final partial entry was retired. This implementation has an eight-longword, 32-byte FIFO. The partial tail hadn't been counted as a complete FIFO entry, but completing it still caused a normal decrement. That made the sequencer behave as though another full FIFO's worth of data remained to be written.

![Before-and-after timing illustration of partial-tail retirement: the old decrement turns a zero complete-entry count into eight and causes extra writes; the fixed path keeps the count at zero and retires the tail once.](Images/dma-update/partial-tail-before-after.svg)

*These timing illustrations show event order from the documented reproductions, not exported simulator waveforms or measured pin timings. Spacing is not to scale, and repeated extra cycles are compressed. The same rows and event markers are used before and after the fix so the behavior can be compared directly.*

An isolated experiment suppressing the decrement when empty made selected failing cases pass. That was useful confirmation, but it wasn't enough for the final fix. Occupancy, pointer advancement, partial-entry handling and flush completion all needed to agree.

## Bug two: reporting FIFO empty before the transfer finishes

The next question was what happens when software explicitly flushes those remaining bytes. We extended the tests with A3000 AmigaOS-compatible and Linux-compatible register sequences, including their different byte/word accesses and cleanup behavior. The AmigaOS profile flushes in both directions; the Linux profile flushes received data on SCSI-to-memory transfers and follows its own interrupt-clear and stop sequence.

Crucially, these tests poll the FIFO-empty status immediately after the flush access. There is no convenient settling delay hiding the interval where the hardware is still working. We also added completed transfers of 256–514 bytes and larger requests interrupted after only part of their data had arrived. Those interrupted requests are important: even a normally well-aligned transfer can leave a partial FIFO entry when the peripheral stops requesting bytes.

This expanded the suite to **318 scenarios: 259 passed and 59 failed**. All previously passing DMA scenarios and the 12 existing regressions remained passing. The extra coverage exposed a second problem: software could see “FIFO empty” before the received data was safely committed to memory.

For example, a completed 258-byte transfer using 16-bit DSACK could report empty after only 256 bytes had been written. Some short interrupted transfers reported empty before any memory transaction had happened. Software could then issue STOP while the tail was still pending.

![Before-and-after timing illustration of a one-byte interrupted read with a delayed grant. Before, software sees empty and stops before the byte reaches memory. After, status remains not empty until the padded two-byte write completes and the bus is released.](Images/dma-update/flush-completion-before-after.svg)

*This uses the one-byte interrupted-transfer case to isolate the completion problem. Raw FIFOEMPTY is high because there are no complete entries, even though a byte remains in the partial entry. Before the fix, an early poll can therefore lead to STOP without a memory write. After the fix, FLUSHFIFO keeps the software-visible status at “not empty” until completion. High means logically asserted here; these are not active-low socket waveforms. The first poll and later poll are separate CPU transactions, with the CPU yielding the bus in between.*

## The RTL fixes and OS compatibility

That gave us two concrete requirements for the RTL: retire a partial entry correctly, and don't report flush completion until the final memory cycle really has finished.

The fix adds a registered flag identifying whether the dispatched FIFO entry is a partial flush tail. It stays valid through memory wait states and both halves of a split 16-bit transfer. Completing that entry no longer decrements the count of complete entries, and the sequencer releases the bus instead of redispatching the same residual bytes. The existing pointer behavior is preserved, including the separate upper one/two-byte tail path.

Flush acknowledgement now happens at bus release, after the final memory response has been accepted and the registered address/data strobes have been released. The software-visible FIFO-empty status is also qualified with `!FLUSHFIFO`. Internally, the sequencers still see raw FIFO occupancy; software sees empty only after the pending flush has completed.

That distinction is the heart of the fix. “There are no complete entries in the FIFO” and “all received bytes have reached memory” are different conditions.

The partial-entry register lives alongside the other CLK90 registers in `CPU_SM.v`, with its next-value logic in `CPU_SM_INTERNALS.v`. No extra pipeline stage was introduced by that placement. The shared FIFO counter, Ramsey ACR snoop, register addresses, access widths and bus acquisition rules were left intact. The fix does not require changes to AmigaOS or Linux, or extra driver delays to make cleanup work.

## Results: all 354 DMA scenarios pass

After the correction, the three-byte reproduction writes the expected four bytes. The 258-byte DSACK16 case commits all 258 bytes before software sees empty. The one-byte interrupted Linux case completes its padded two-byte write before STOP.

We then added another 36 scenarios specifically to make future regressions harder to miss. These include repeated STOP/start transfers without resetting the board model, direction changes, partial tails, FIFO wraparound, and alternating supported address alignments. More demanding arbitration cases combine a previous bus owner, a 1.6-microsecond grant delay, three memory wait states and a different acknowledgement phase, with Ramsey-04 and Ramsey-07 coverage.

The final matrix looks like this:

| Transfer direction | STERM | 32-bit DSACK | 16-bit DSACK |
| --- | ---: | ---: | ---: |
| SCSI to memory | 59/59 | 59/59 | 59/59 |
| Memory to SCSI | 59/59 | 59/59 | 59/59 |

All 59 previously failing cases now pass. The original tests remain in the suite, and none of the failures were hidden with skips or expected-failure markers.

## Keeping these bugs from coming back

There are several other safeguards behind those numbers:

- The scoreboards check exact payloads, every memory write's allowed span, address progression, peripheral byte counts, bus ownership and bounded read prefetch. Correct payload bytes alone aren't enough.
- A memory snapshot at the first observed FIFO-empty status verifies that received data is already committed before software stops DMA.
- Deliberately broken copies of the RTL were used to check that the harness catches bus contention, incorrect FIFO byte selection, premature bus takeover and an incorrect ACR snoop. These were verification experiments, not shipped changes.
- The DMA launcher now forces recompilation. We found that the simulator cache could miss changes in indirectly included RTL files, so stale binaries must not be allowed to give a misleading pass.
- The existing smoke test's memory responder now waits for either another address strobe or bus release. Keeping FLUSH asserted until completion exposed its old assumption that FLUSH always promised another transaction; its payload checks were retained.
- The GitHub test workflow runs the expanded suite with a 900-second overall timeout instead of 180 seconds. Individual transaction and polling timeouts remain bounded, and simulation artifacts are retained for investigating failures.

The simulator and Quartus environments are pinned in `tools/toolchain.json`, and the full suite passed again after the register-placement cleanup. Quartus also built the 10M02, 10M04 and 10M16 variants with zero errors.

## What still needs hardware validation

This is a functional DMA milestone, rather than a claim that every reported hardware issue is now solved. The harness doesn't boot either operating system or emulate a complete SCSI command session, accelerator or Zorro implementation. Socket timing sign-off and testing on physical machines remain release requirements. The work in this commit did not flash hardware, and these results alone aren't grounds for closing individual GitHub issues.

## Which GitHub issues might benefit?

So which of the GitHub reports might this help? **The connections below are working hypotheses, not confirmed fixes.** Having reviewed the issue descriptions and follow-up comments on 22 November 2026, these are the cases I'd put first in the hardware retest queue.

### Linux boot failures: issue #23

**[Issue #23: Linux/m68k fails to boot](https://github.com/mbtaylor1982/ReSDMAC/issues/23)** is the strongest candidate. The reporter found that adding `wd33c93=nodma:1` allowed the system to reach the login prompt. That is a particularly useful clue because it points towards the DMA path. Missing final bytes or an overrun into adjacent memory could plausibly produce the reported instruction faults and kernel crashes. We now reproduce and fix both failure mechanisms under Linux-compatible cleanup sequences. However, the reported kernel is an old 2.0.33-based build; our transaction model isn't a boot test of that exact driver and kernel. The decisive test is the same machine and disk image booting reliably with DMA enabled. [DMA-disabled test result](https://github.com/mbtaylor1982/ReSDMAC/issues/23#issuecomment-3487989920).

### ShapeShifter crashes: issue #22

**[Issue #22: ShapeShifter cannot boot its Mac OS hardfile](https://github.com/mbtaylor1982/ReSDMAC/issues/22)** is another promising candidate. In the follow-up testing, a minimal Mac OS image failed from disk but booted successfully after being copied to RAM Disk. Adding a disk-backed image brought crashes back after further use. That fits a possible storage-transfer corruption problem, and either of the fixed DMA defects could explain how a disk read ends up looking like an application or guest-OS crash. It doesn't identify the exact defect on its own: the hardware retest needs to repeat the disk-backed boot and sustained access, rather than just show that ShapeShifter starts once. [RAM Disk comparison](https://github.com/mbtaylor1982/ReSDMAC/issues/22#issuecomment-3498675806).

### Accelerator compatibility: issues #20, #17 and #18

**The accelerator reports—[A3660 #20](https://github.com/mbtaylor1982/ReSDMAC/issues/20), [Z3660 #17](https://github.com/mbtaylor1982/ReSDMAC/issues/17) and [TF4060 #18](https://github.com/mbtaylor1982/ReSDMAC/issues/18)—are possible beneficiaries, with less direct evidence.** Different arbitration delays and software polling rates could expose premature flush completion more readily on one configuration than another. The new delayed-grant and immediate-poll tests exercise that possibility, but don't reproduce those accelerator boards. In #20, an earlier register-access fix already removed one crash while leaving HDD boot broken, so these DMA changes are a reasonable candidate for the remaining failure—not an explanation for every symptom in that thread. Electrical timing or another interface problem could still be responsible. [A3660 follow-up](https://github.com/mbtaylor1982/ReSDMAC/issues/20#issuecomment-2686474113).

### CyberStorm Mk2: a weaker connection

I'd be more cautious about **[CyberStorm Mk2 #15](https://github.com/mbtaylor1982/ReSDMAC/issues/15)**. Its original report describes a failure before visible disk activity, which gives us much less evidence that the transfer-tail path is involved. It deserves a retest, but this commit doesn't establish a fix for that board.

### Older issues and unrelated failures

There are also useful historical connections. **[#11, missing final bytes](https://github.com/mbtaylor1982/ReSDMAC/issues/11), [#9, unaligned corruption](https://github.com/mbtaylor1982/ReSDMAC/issues/9), and [#10, large-file copy failures](https://github.com/mbtaylor1982/ReSDMAC/issues/10) were already closed after earlier fixes.** The new coverage helps protect related behavior against regression; we shouldn't present those as newly resolved by this commit. Similarly, [#12](https://github.com/mbtaylor1982/ReSDMAC/issues/12#issuecomment-2495480598) was traced to SCSI termination, and [#16](https://github.com/mbtaylor1982/ReSDMAC/issues/16#issuecomment-2511622332) concerned the Fastlane Z3's own DMA controller. There is no basis for claiming this FIFO fix resolves either of those.

## Next steps on real hardware

My expectation is that these changes could remove a shared cause behind some of the storage-related reports, with #23 and #22 the most informative places to start testing. We don't yet have evidence to say they resolve the majority of outstanding issues. Repeating the original failing workloads on the affected hardware, with DMA enabled and data-integrity checks, is what will turn those hypotheses into issue closures.

What we do have now is a reproducible explanation for two real transfer failures, focused RTL corrections, and tests that check the point where hardware completion becomes visible to software. That gives us a much firmer foundation for the next round of testing on actual A3000 systems.

## Technical reports and reproduction details

For anyone wanting the detailed traces, coverage boundaries and reproduction instructions, the supporting reports are [DMA verification](DMA_VERIFICATION.md), [the original failure results](DMA_TEST_RESULTS.md), [the OS-compatible sequence tests](DMA_OS_SEQUENCES.md) and [the RTL correction results](DMA_RTL_FIX_RESULTS.md). Some of those documents preserve the earlier failing checkpoints; the 354-case passing result above is the final outcome recorded for this commit.
