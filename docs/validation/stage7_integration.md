# Stage 7: system integration - validation status

> Status before any hardware test. For current results see the
> [final validation report](final_validation_report.md).

Date: 2026-12-29. Tasks t37 and the software part of t38. Branch `stage7-integration`,
software-validated checkpoint, implementation not finally approved. **Host and static results only: nothing was flashed or run on the board. The
integrated system is not physically validated.**

## What was built

```text
USART2 ISR -> ring buffer (byte + time) -> parser -> dispatcher -> serializer -> UART TX
              \_ interrupt context _/     \_______________ main loop (app_poll) ________/
```

| Area | Files |
|---|---|
| 1 ms time base | `firmware/drivers/systick.c`, `firmware/include/systick.h` |
| Time-stamped RX queue, consumer-side discard | `firmware/drivers/ring_buffer.c`, `firmware/include/ring_buffer.h` |
| ISR to ring buffer, error count accessor, blocking write | `firmware/drivers/uart.c`, `firmware/include/uart.h` |
| Hardware-independent application layer | `firmware/src/app.c`, `firmware/include/app.h` |
| PRIMASK save/restore | `firmware/drivers/critical.c`, `firmware/include/critical.h` |
| Start-up PWM and wiring | `firmware/drivers/servo.c`, `firmware/src/main.c` |
| SysTick register block | `firmware/include/stm32f446re.h` |
| Tests | `tests/unit/test_{systick,uart,servo,ring_buffer}.c`, `tests/integration/test_app.c` |

Parser, dispatcher, serializer and CRC are unchanged.

## Reproduce

MSYS2 UCRT64 shell, repository root:

```sh
make clean && make
make test
python tools/measure_footprint.py
python tests/unit/robustness/mutate_app.py
python -m pytest tests/unit -q
arm-none-eabi-nm -u build/firmware.elf           # expect no output
```

WSL or Linux: `python3 tests/unit/robustness/run_sanitizers.py`

## Results

| Check | Result |
|---|---|
| Baseline before the change | 119 / 119 pass, text 1972, bss 16 |
| Firmware build, `arm-none-eabi-gcc` 16.2.0, `-Wall -Wextra` | PASS, no warnings |
| `make test`, host gcc 16.2.0 | 155 / 155 pass |
| Same suites under ASan + UBSan (WSL, gcc 15.2) | 155 / 155 pass, no report |
| Parser fuzz, 1000000 frames, under the sanitizers | no report |
| Existing CRC cross-check, parser and dispatcher differential and mutation scripts | PASS |
| `mutate_app.py` | 18 of 18 mutations detected |
| Python tests in `tests/unit` | 22 pass |
| Image at `-Os` and `-O2` | links; not tested further |
| Undefined symbols; `memcpy`, `memset`, `__atomic` references in the `-O0` image | none |

Test counts: ring buffer 22 (was 19), CRC 25, parser 38, serializer 7, dispatcher 21,
systick 4, uart 7, servo 2, protocol path 9, application 20.

The existing ring buffer and protocol path tests were changed only for the new push and pop
signatures. No assertion was removed; the fill/drain helpers now also check timestamps.

### Strict warnings

`-Wpedantic -Wconversion -Wshadow -Wstrict-prototypes -Wmissing-prototypes -Wundef` at
`-O0/-Os/-O2/-O3`: no warning in the new code. Warnings remain on lines that predate stage 7:

| Location | Warning |
|---|---|
| `servo.c`, angle to pulse conversion | `-Wconversion` |
| `main.c`, `EXTI15_10_IRQHandler` | `-Wmissing-prototypes` |
| `startup.c`, handlers and `[a ... b]` initializers | `-Wmissing-prototypes`, `-Wpedantic` |
| `startup.c`, copy and zero loops at `-O3` | `-Wstringop-overflow` (linker symbols seen as size 0) |

### Interrupt bindings, read from the ELF

| Vector | Exception | Bound to |
|---|---|---|
| 1 | Reset | `Reset_Handler` |
| 15 | SysTick | `SysTick_Handler` (strong, replaces the weak alias) |
| 54 | IRQ38 USART2 | `USART2_IRQHandler` |
| 56 | IRQ40 EXTI15_10 | `EXTI15_10_IRQHandler` |

The disassembly of `critical_enter` / `critical_exit` shows `mrs PRIMASK`, `cpsid i` and
`msr PRIMASK`; there is no unconditional `cpsie`.

## SysTick registers and timing

| Register | Address | Use |
|---|---|---|
| `STK_CTRL` | `0xE000E010` | bit 0 ENABLE, bit 1 TICKINT, bit 2 CLKSOURCE (1 = processor clock) |
| `STK_LOAD` | `0xE000E014` | reload, 24 bits |
| `STK_VAL` | `0xE000E018` | current value, a write clears it |

Reload = 16 000 000 / 1000 - 1 = 15999. One period is 16000 clocks = 1.000 ms, within the HSI
tolerance. The 32-bit millisecond counter wraps after about 49.7 days.

## Memory

`tools/measure_footprint.py`, `-O0`:

| Item | Before | After |
|---|---|---|
| Flash (text + data) | 1972 B | 5764 B (1.1 % of 512 KiB) |
| Static RAM (data + bss) | 16 B | 560 B (0.4 % of 128 KiB) |
| Ring buffer object | 76 B | 332 B |

| RAM detail | Bytes |
|---|---|
| `AppContext` (static, includes the ring buffer) | 536 |
| Millisecond counter, RX buffer pointer, UART diagnostics | 24 |
| Ring buffer: 256 B of timestamps added, 0 B padding | +256 |
| Rejected: array of `{uint8_t, uint32_t}` structs would be 524 B (3 B padding per slot) | +448 |

| Stack, `-O0` | Bytes |
|---|---|
| Thread mode, deepest: `Reset_Handler -> main -> app_poll -> answer_request -> dispatcher_handle -> handle_get_status -> read_diagnostics -> ring_buffer_get_dropped` | 200 |
| Exception frame | 36 |
| Deepest ISR: `USART2_IRQHandler -> uart_rx_handle -> ring_buffer_push` | 120 |
| **Worst case** | **356** |

This is a static estimate from GCC frame sizes and the disassembly call graph, with indirect
calls listed by hand in the script. Fault handlers are not included. All interrupts keep
priority 0, so they do not nest. It has not been measured on the target, and the linker script
reserves no stack region and has no overflow check.

## Loss recovery semantics

- `app_poll()` compares both counters with the last seen values before every byte it pops.
- On a change it reads the counters, stores the new values and sets `tail = head` with
  interrupts masked, then resets the parser. `head`, the counters and the buffer are untouched.
- **Acceptance point:** the same check, made again after the parser reports a complete packet.
  If it passes, the packet is dispatched and answered whatever happens later.
- Loss detected before acceptance: no response, no servo call. The host times out after 200 ms.
- Errors counted before `app_init()` are not treated as new loss.

## Blocking transmission budget

115200 8N1 is 86.8 us per byte.

| Quantity | Value |
|---|---|
| Longest response produced (GET_STATUS, 17 bytes) | 1.48 ms |
| Longest frame the protocol allows (38 bytes) | 3.30 ms |
| Bytes that can arrive during 1.48 ms at full line rate | 17 |
| Ring buffer capacity | 63 bytes = 5.47 ms |
| Host timeout | 200 ms |

For a Stop-and-Wait host the buffer cannot overflow during transmission. These are calculated,
not measured; CPU time per byte at `-O0` is not measured either.

## Requirement traceability

Protocol requirements and test cases are in sections 5.2 and 9 of the
[specification](../protocol/protocol_specification.md).

| Requested coverage | Test(s) in `test_app.c` unless noted |
|---|---|
| All commands | `every_command`, `rejected_commands_never_move_the_servo` |
| Exact serialized responses | `every_command` (PING, SET_ANGLE, GET_ANGLE, SET_LIMITS), `get_status_reports_both_counters`, `rejected_commands...` |
| Invalid CRC and invalid commands | `invalid_crc_is_silent`, `rejected_commands...` |
| UART error injection | `uart_error_discards_pending_bytes`, `test_uart.c` |
| Ring buffer overflow | `overflow_discards_and_keeps_counters` |
| Loss during a partial frame | `loss_during_a_partial_frame_resets_the_parser` |
| Loss before dispatch | `loss_before_dispatch_drops_the_packet` |
| Recovery, then a valid PING | every loss test ends with it |
| Delayed processing | `delayed_processing_uses_reception_times` |
| Inter-byte timeout | `gap_between_reception_times_drops_the_frame`, `idle_timeout_drops_a_partial_frame`, `byte_arriving_before_the_idle_snapshot_is_kept` |
| Timer rollover | `timeout_across_counter_rollover` |
| Rejected commands never move the servo | `rejected_commands_never_move_the_servo` |
| Start-up state | `startup_is_silent_and_reports_135`, `test_servo.c` |

## Decisions and alternatives

| Decision | Alternative | Reason, and cost |
|---|---|---|
| Parallel `data[]` and `timestamp_ms[]` | Array of structs | 192 B less, no padding; the pair is linked by index only |
| 32-bit timestamps | 8 or 16-bit | Direct comparison with the clock and no ambiguity after a long stall; 256 B |
| Capacity kept at 64 slots | Larger | Enough for Stop-and-Wait (budget above) |
| `uart_rx_handle(usart)` behind the ISR | Test only on hardware | The real ISR body runs on the host; one extra call per interrupt |
| Injected dependencies in `app` | Call drivers directly | Testable without the board; indirect calls, and the stack script lists them |
| Discard everything on loss | Keep bytes around the loss | The counters carry no position; may drop a good packet |
| Check counters before every byte | Once per poll | Prompt reset; a short critical section per byte |
| Blocking TX | TX ring buffer or DMA | Simple and bounded for 17 bytes; the main loop does nothing else meanwhile |
| `servo_pwm_init()` loads 135 first | Init at 45, then command 135 (previous code) | The old order emitted at least one 1.25 ms pulse |
| RX not enabled if `systick_init()` or `app_init()` fails | Run anyway | Fails silent; the PWM still holds 135 |

## Limitations

- `uart_send_byte()` waits for TXE without a timeout. No watchdog.
- PA6 goes high when connected to the stopped timer and the counter starts a few instructions
  later, so the first pulse is longer than 1.75 ms by that time (expected around 1 us, not
  measured). The pin is floating from reset until then.
- Timestamps are taken in the ISR. USART2 and SysTick share a priority, so a timestamp can be
  one tick old. The 20 ms timeout has 1 ms resolution.
- Continuous pipelining, for example back-to-back GET_STATUS requests (6 bytes in, 17 out),
  overflows the buffer and triggers recovery.
- A host recovery procedure (REQ-PROTO-006) and the host tool do not exist yet.
- A servo command made through the debugger does not update the dispatcher's requested angle.
- `critical.c` and `main.c` are not compiled for the host; they are covered by build and
  disassembly checks only.

## Hardware tests pending

All **NOT RUN**.

| ID | Test |
|---|---|
| TC-011..019 | USART2 register configuration, re-run on this image |
| TC-020..024 | Interrupt reception, overrun injection, recovery, BREAK (never run yet) |
| TC-006..010 | `servo_set_angle()` regression, since start-up changed |
| TC-PROTO-015 | Accepted SET_LIMITS leaves the pulse unchanged |
| TC-PROTO-016 | Limits return to default after reset |
| TC-PROTO-017 | SET_ANGLE over UART, pulse captured; unchanged after a rejection |
| TC-PROTO-018 | Every command round trip within 200 ms, with exact response bytes |
| TC-PROTO-019 | Corrupted request: timeout, no retry |
| TC-PROTO-023 | Counters are 0 after reset |
| TC-PROTO-026 | Host recovery after a timeout (procedure still to be defined) |
| TC-PROTO-042 | First PWM pulse from reset, on the logic analyzer |
| HW-7-01 | SysTick period: counter against a host clock or a capture |
| HW-7-02 | Overrun or framing error on the board, then GET_STATUS count and a valid PING |
| HW-7-03 | Ring overflow from a flooding host, then recovery |
| HW-7-04 | Frame split by less and by more than 20 ms |
| HW-7-05 | Continuous traffic: no unexpected drops or errors, timing of responses |
| HW-7-06 | Stack high-water mark against the 356 B estimate |
| HW-7-07 | Button and LED (EXTI13) still work |

The host tool and runner for these tests were added after this checkpoint: see the
[hardware test plan](stage7_hardware_test_plan.md), which also lists HW-7-08 (servo motion).
