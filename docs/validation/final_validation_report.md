# Final validation report, MVP v1.0

Date: 2026-12-29, updated 2026-12-30 with a second board session (section 9). This report consolidates the hardware phases A, B and C and the final software regression. It is the reference for the project's status; earlier stage reports describe the state at their own time.

## 1. Summary

| Set | Total | PASS | Other |
|---|---|---|---|
| C unit and integration tests (host) | 155 | 155 | |
| Python tests of the PC tools and test logic | 104 | 104 | |
| Hardware test IDs | 41 | 38 | 1 PARTIAL, 1 NOT RUN, 1 INCONCLUSIVE |

The three open hardware items:

| ID | Verdict | Reason |
|---|---|---|
| HW-7-08, servo motion | **PARTIAL** | Movement confirmed by the operator. Behaviour at reset was excluded, because the MCU was not to be reset while the servo was powered. |
| TC-PROTO-042, first PWM pulse after reset | **NOT RUN** | PA6 floats during reset, so the start of the first pulse cannot be seen without a pull-down resistor. Two attempts produced no measurement. |
| TC-024, framing error by BREAK | **INCONCLUSIVE** | The ST-LINK turns a serial BREAK into a target reset, so the fault never reaches USART2. HW-7-13 injects a framing error in another way and passes. |

### What the results do and do not show

- **Logical state:** GET_ANGLE returns the last accepted angle. It is not a measurement.
- **PWM output:** measured on PA6 with a logic analyzer.
- **Physical movement:** one overall visual confirmation by the operator, without load. **The servo's position was never measured.** Mechanical accuracy, repeatability and operation under load are not verified.

## 2. Configuration under test

| Item | Value |
|---|---|
| Board | NUCLEO-F446RE, 16 MHz HSI, ST-LINK V2J33M25 |
| Firmware | source of commit `316666a`; no firmware source or makefile change since |
| ELF run on the board | SHA-256 `53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678` |
| Binary | SHA-256 `ecf0b71735771447aea86166525ab304df2becb898683016b22e7e2129cf4c68`; a fresh clone builds the identical file |
| Flash check | Flash compared with the ELF in the UART, protocol and TC-006..010 runs. Not compared during the servo run, where no debugger was attached. |

Runs marked "dirty" in the evidence had uncommitted changes to tools, tests or documents, not to the firmware.

## 3. Hardware results

Paths are relative to [`evidence/`](evidence/).

| Test ID | Check | Verdict | Evidence of the final run |
|---|---|---|---|
| TC-006, 007, 008, 010 | Pulse and frequency at 135, 0, 180, 63 degrees | PASS | [servo 151719Z](evidence/servo/TC-006-009-servo-angle/20261229T151719Z/report.md) |
| TC-009 | 200 degrees clamped by the driver | PASS | [servo 151801Z](evidence/servo/TC-006-009-servo-angle/20261229T151801Z/report.md) |
| TC-011..019 | USART2, clock and pin registers | PASS | [uart 150257Z](evidence/uart/TC-011-019-usart2-config/20261229T150257Z/report.md) |
| TC-020..023 | Interrupt reception, overrun, recovery | PASS | [uart 150434Z](evidence/uart/TC-020-024-usart2-irq/20261229T150434Z/report.md) |
| TC-024 | Framing error by BREAK | INCONCLUSIVE | same report |
| TC-PROTO-016, 018, 019, 023, 026 | Limits after reset, round trip, corrupted request, counters, host recovery | PASS | [protocol 150936Z](evidence/protocol/stage7/20261229T150936Z/report.md) |
| HW-7-01..06, HW-7-09 | SysTick, error recovery, overflow, timeout, 1000 requests, stack, rejections | PASS | same report |
| HW-7-07 | Button and LED | PASS (operator) | [phase A](stage7_phase_a_results.md); no log file, the observation and register value are recorded there |
| TC-PROTO-015, 017, HW-7-10 | PWM through the protocol, limits, rejections | PASS | [protocol 151824Z](evidence/protocol/stage7/20261229T151824Z/report.md) |
| TC-PROTO-042 | First PWM pulse after reset | NOT RUN | same report |
| HW-7-11..14 | UART lines decoded, end angles over UART, framing error, 60 s of traffic | PASS | [uart-line 082537Z](evidence/protocol/uart-line/20261230T082537Z/report.md) |
| HW-7-08 | Servo motion | PARTIAL | [servo motion 154644Z](evidence/servo/HW-7-08-servo-motion/20261229T154644Z/report.md), [phase B](stage7_phase_b_results.md) |

### Measurements

| Quantity | Measured | Expected |
|---|---|---|
| PWM frequency | 49.90 to 49.94 Hz | 50 Hz, HSI tolerance |
| Pulse at 0 / 90 / 180 degrees | 1001.7 / 1502.6 / 2003.5 us | 1000 / 1500 / 2000 us |
| Pulse during the servo run, 90 / 45 / 135 / 90 | 1504.7 / 1252.7 / 1753.8 / 1503.0 us | 1500 / 1250 / 1750 / 1500 us |
| Pulse after the rejected request in the servo run | 1502.6 us | unchanged, 1500 us |
| SysTick rate against the PC clock | 998.5 per second | 1000 +/- 15 |
| Slowest response in 1000 requests, seen by the PC, USB included | 6.0 ms | below 200 ms |
| Deepest stack use seen | 348 bytes (340 on 2026-12-29) | static estimate 356 bytes |

## 4. Phase C: robustness

The robustness checks ran in phase A on the board alone, except HW-7-10, which ran in phase B with the analyzer. They were not repeated with the servo powered.

| Behaviour | On hardware | On the host only |
|---|---|---|
| UART overrun: counted, bytes dropped, next request answered | TC-020..023, HW-7-02 | |
| Framing error: counted once, byte discarded, next request answered | HW-7-13 | `test_uart.c` |
| Parity and noise errors | | `test_uart.c` |
| Ring buffer overflow and recovery | HW-7-03: 41 bytes dropped, next PING answered | |
| Corrupted packet (CRC) | TC-PROTO-019, HW-7-10 | every single-bit flip, 1,000,000 fuzz frames |
| Truncated packet | TC-PROTO-026, HW-7-04 (split by 100 ms) | exact 19 / 20 ms threshold |
| Length above 32 | | parser and integration tests |
| Continuous Stop-and-Wait traffic | HW-7-05: 1000 requests, 0 failures; HW-7-14: 17851 requests in 60 s, 0 failures | |
| Back-to-back requests without waiting | HW-7-03, only as an overflow test | both of two queued requests answered |
| Pending data discarded on loss, acceptance point, critical sections | | `test_app.c`, mutation tests, disassembly |
| Counter and clock wrap-around | | dropped-byte counter and millisecond clock; **UART error counter not tested** |
| Stack use | HW-7-06, for the paths this traffic reached | static call-graph estimate |

## 5. Requirement traceability

Requirements are defined in the [protocol specification](../protocol/protocol_specification.md). "HW" means a check on the board covers the requirement, within the limits in the note. "Host" means it was verified on the PC only.

| REQ-PROTO | Host tests | Hardware tests | Verified | Note |
|---|---|---|---|---|
| 001 | | TC-011..019, TC-PROTO-018 | HW | |
| 002, 003 | `test_hostproto.py` | TC-PROTO-018, 019, HW-7-05 | HW | |
| 004 | `test_hostproto.py` | TC-PROTO-019 | HW | The write count is checked on the host |
| 005, 074 | | | Review | |
| 006 | `test_hostproto.py` | TC-PROTO-026 | HW | For the **proposed** procedure, see section 8 |
| 007 | TC-PROTO-027 | HW-7-03 | HW | |
| 010, 011, 013, 020, 021, 022 | TC-PROTO-001, 002, 005, 006 | TC-PROTO-018 | HW | On hardware only through the exact frames exchanged |
| 012 | TC-PROTO-003, 028 | | Host | |
| 014 | TC-PROTO-012, 028 | | Host, review | |
| 030..033 | TC-PROTO-002, 007, 008 | TC-PROTO-018, HW-7-09 | HW | |
| 040 | TC-PROTO-009 | TC-PROTO-017, HW-7-12 | HW | PWM, not physical angle |
| 041, 042 | TC-PROTO-009 | HW-7-09, HW-7-10 | HW | |
| 050, 051 | TC-PROTO-010, 021 | TC-PROTO-018, HW-7-09 | HW | |
| 060 | TC-PROTO-011 | TC-PROTO-018 | HW | |
| 070 | TC-PROTO-012 | HW-7-03, TC-PROTO-018 | HW | Counter values above 255 on the host only |
| 071 | | TC-PROTO-023 | HW | |
| 072 | TC-PROTO-024 | TC-022, HW-7-02, HW-7-13 | HW | ORE and FE; PE and NF on the host |
| 073 | TC-PROTO-025 | | **PARTIAL** | Wrap of the UART error counter is not tested |
| 080, 084 | TC-PROTO-013 | TC-PROTO-016 | HW | |
| 081, 082 | TC-PROTO-014, 020 | HW-7-09 | HW | min == max on the host only |
| 083 | `test_dispatcher.c` | TC-PROTO-015 | HW | PWM output |
| 090 | TC-PROTO-005 | TC-PROTO-019, HW-7-10 | HW | |
| 091 | TC-PROTO-004 | | Host | |
| 092, 093, 095 | TC-PROTO-007, 008, 022 | HW-7-09 | HW | |
| 094 | TC-PROTO-005, 008, 009, 014 | HW-7-09, HW-7-10 | HW | |
| 096 | TC-PROTO-033 | HW-7-04 | HW | 5 ms and 100 ms only; the 20 ms threshold on the host |
| 097, 098, 099 | `test_parser.c`, `diff_parser.py` | | Host | |
| 100, 101, 102 | TC-PROTO-028..031, `diff_dispatcher.py` | | Host | |
| 103 | TC-PROTO-032, 033 | HW-7-04 | Host | HW-7-04 cannot tell reception time from processing time |
| 104, 106, 107, 108 | TC-PROTO-034, 036, 037, 038 | | Host | |
| 105 | TC-PROTO-035 | HW-7-02, HW-7-13 | HW | ORE and FE |
| 109 | TC-PROTO-039 | HW-7-05 | Host | HW-7-05 lists it, but Stop-and-Wait traffic does not receive while transmitting |
| 110 | TC-PROTO-040 | TC-PROTO-042: NOT RUN | **Host only** | Register configuration checked; the output pulse was not |
| 111 | TC-PROTO-033, 041 | HW-7-01 | HW | Tick rate; wrap-around on the host |

## 6. Failed and incomplete attempts

All original runs are kept.

| Run | Result | Cause | Resolution |
|---|---|---|---|
| uart `20261229T145720Z` | TC-020, 022, 023 FAIL | Test tool: the CPU stayed halted after a GDB detach | Tool fixed, passed in `150311Z` and `150434Z` |
| uart `20261229T150311Z` | TC-024 FAIL | BREAK reset the board; the runner took a counter going backwards for a firmware failure | Runner now reports INCONCLUSIVE. **This is a change of verdict rule**, backed by the MCU's reset flags |
| protocol `20261229T151606Z` | TC-PROTO-017 NOT RUN | Analyzer lost USB transfers | Passed in `151706Z` and `151824Z` |
| protocol `20261229T151606Z`, `151824Z` | TC-PROTO-042 NOT RUN | PA6 floats during reset | Open |
| servo `20261229T151719Z` | TC-009 NOT RUN | Analyzer lost USB transfers | Passed in `151801Z` |
| servo motion `20261229T154522Z` | PWM NOT RUN | Analyzer had lost its RAM firmware | Firmware reloaded, passed in `154644Z` |
| uart `20261222T094420Z`, servo `20261216T155447Z`, `20261221T130455Z`, `20261221T130608Z` | FAIL / NOT RUN | Earlier stages | Later runs passed |

Before these fixes the host tool also lost response bytes on the real port (3 of 50 replies complete). Details: [phase A](stage7_phase_a_results.md). No firmware defect was found on hardware.

HW-7-09 and HW-7-10 were added during phases A and B. The descriptive text of HW-7-10 first said 1667 us at 120 degrees; the check itself always used 1666 us, the value of the firmware's integer division. The text was corrected.

## 7. Final software regression

Run on fresh clones of commit `d6d65b2`. Logs: [`evidence/software/20261229T160350Z-final-regression/`](evidence/software/20261229T160350Z-final-regression/) (lines with local file paths removed). Later commits up to the release change documents, one description text and a plotting script.

| Check | Result |
|---|---|
| Firmware build, `arm-none-eabi-gcc` 16.2.0, `-Wall -Wextra -O0` | PASS, 0 warnings |
| `make test` | 155 / 155: ring buffer 22, CRC 25, parser 38, serializer 7, dispatcher 21, SysTick 4, UART 7, servo 2, protocol path 9, application 20 |
| `pytest tests` | 82 / 82; 104 / 104 on 2026-12-30, after the demo and UART line tests were added |
| Same C tests under ASan and UBSan (WSL) | 155 / 155, no report |
| Parser fuzzing under the sanitizers | 1,000,000 frames, 19.7 million bytes, no report |
| CRC against two other implementations | 77,576 inputs identical |
| Parser and dispatcher against separate Python models | 271,057 bytes and 200,000 requests identical |
| Mutation tests | parser 15 / 15, dispatcher 17 / 17 (one more is equivalent and survives as expected), application 18 / 18 |
| Hardware cases against the firmware simulator | 10 SIM-PASS, 8 need the board; not hardware evidence |

**Tools without unit tests:** `tests/hardware/run_servo_motion.py` and `tools/hwtest/load_fx2lafw.py`. Each was used successfully once with real equipment. `tools/plot_servo_run.py`, which only draws a figure, has none either.

### Memory

| Item | Value | Kind |
|---|---|---|
| Flash | 5764 bytes (1.1 % of 512 KiB) | from the ELF |
| Static RAM | 560 bytes (0.4 % of 128 KiB) | from the ELF |
| Worst-case stack | 356 bytes | **static estimate**: main 200 + exception frame 36 + USART2 interrupt 120; fault handlers excluded |
| Deepest stack seen | 348 bytes | **measured on the board** (HW-7-06), only for the paths the test reached |

The measured value is a lower bound for the true maximum, not proof of it. The linker script reserves no stack region and nothing detects an overflow.

## 8. Decision needed: OQ-08, host recovery after a timeout

REQ-PROTO-006 requires a deliberate recovery step after a timeout but leaves its content open. The host tool implements this **proposal, which is not approved yet**:

1. Refuse new requests.
2. Discard input until the line has been quiet for 250 ms, for at most about 2 s.
3. Send one PING and require STATUS_OK. If that fails, stay blocked.

The failed request is not repeated, because it may have been executed. The caller can ask with GET_ANGLE or GET_STATUS.

| For | Against |
|---|---|
| 250 ms is longer than the 200 ms response timeout and the 20 ms inter-byte timeout, so an old response or partial frame is gone before the PING | Every timeout costs at least 250 ms |
| No protocol or firmware change | Without sequence numbers, a response later than the quiet period could still be mistaken for a new one |

Tested on hardware after a truncated request (TC-PROTO-026), a corrupted one (TC-PROTO-019) and an overflow (HW-7-03). A late response was tested on the host only.

**Recommendation:** approve it as it is. If approved, move OQ-08 to the resolved questions and add the three steps to the specification as a requirement.

## 9. Second board session, 2026-12-30

Same firmware image: the rebuilt ELF has the SHA-256 of section 2. Servo and its supply disconnected, no pull-down resistor on PA6. Analyzer on PA6, PA2 and PA3.

| Set | Verdict | Evidence |
|---|---|---|
| TC-006..010 | PASS | [servo 081335Z](evidence/servo/TC-006-009-servo-angle/20261230T081335Z/report.md) |
| TC-PROTO-016, 018, 019, 023, 026, HW-7-01..06, HW-7-09 | PASS | [protocol 081400Z](evidence/protocol/stage7/20261230T081400Z/report.md) |
| TC-PROTO-015, TC-PROTO-017, HW-7-10 | NOT RUN, then PASS | Analyzer driver on the PC crashed in `081400Z`; passed one per process in [081542Z](evidence/protocol/stage7/20261230T081542Z/report.md), [081552Z](evidence/protocol/stage7/20261230T081552Z/report.md), [081602Z](evidence/protocol/stage7/20261230T081602Z/report.md) |
| TC-011..019 | PASS | [uart 082400Z](evidence/uart/TC-011-019-usart2-config/20261230T082400Z/report.md) |
| TC-020..023; TC-024 | PASS; INCONCLUSIVE as before | [uart 082410Z](evidence/uart/TC-020-024-usart2-irq/20261230T082410Z/report.md) |
| HW-7-11..14 (new) | PASS | [uart-line 082537Z](evidence/protocol/uart-line/20261230T082537Z/report.md) |

- **HW-7-11:** all five commands and four rejected requests, decoded from PA3 and PA2, match the bytes sent and received by the PC.
- **HW-7-12:** 1002.1 us at 0 degrees and 2004.1 us at 180 degrees, commanded over UART. Before, the end angles were set through the debugger only.
- **HW-7-13:** `0x00` sent at 57600 baud holds the line low for 156 us. Three of three were counted once each, with the FE flag, no reset, and the next PING answered.
- **HW-7-14:** 17851 requests in 60 s, 4642 of them invalid on purpose; no failure, worst response 7.6 ms.
- **Not run:** HW-7-07 (needs an operator), TC-PROTO-042 and the reset part of HW-7-08 (need the pull-down resistor).

The TC-006..010 `results.json` had local file paths shortened to file names; nothing else was changed.

The recorded demonstration of 2026-12-29 ([report](evidence/demo/20261229T162832Z/report.md)) passed 10 of 10 steps. It does not judge physical movement.
