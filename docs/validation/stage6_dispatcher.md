# Stage 6: command dispatcher and serializer - validation status

Date: 2026-12-29. Branch `ring-buffer`, working tree not committed. **Host results only:
nothing was flashed or run on the board, and the physical system is not validated.**

## What was built

| Area | Files |
|---|---|
| Command dispatcher, handlers, logical state | `firmware/protocol/dispatcher.c`, `firmware/protocol/dispatcher.h` |
| Response serializer, IDs, status codes, packet type | `firmware/protocol/protocol.c`, `firmware/protocol/protocol.h` |
| Unit tests | `tests/unit/test_dispatcher.c`, `tests/unit/test_protocol.c` |
| Software integration test | `tests/integration/test_protocol_path.c` |

`ProtocolPacket` moved from `parser.h` to `protocol.h`, which `parser.h` includes.

## Commands

From the repository root, in an MSYS2 UCRT64 shell:

```sh
make clean && make
make test              # unit tests and the integration test
make test-integration  # integration test alone
python -m pytest tests/unit -q   # needs pytest and numpy
```

Robustness scripts: [`tests/unit/robustness/`](../../tests/unit/robustness/README.md).

## Measured results

| Check | Result |
|---|---|
| Firmware build (`arm-none-eabi-gcc` 16.2.0) | PASS, no warnings |
| Unity: ring buffer / CRC / parser / serializer / dispatcher | 19 / 25 / 38 / 7 / 21, 0 failures |
| Unity: integration (host gcc 16.2.0) | 9, 0 failures |
| Python tests in `tests/unit` | 22 PASS |
| `-Wpedantic -Wconversion -Wshadow -Werror`, ARM, -O0/-Os/-O2/-O3, `protocol.c`, `dispatcher.c` | PASS |
| `memcpy`/`memset`/`str*` references in those objects | none |
| Unity tests under ASan + UBSan (WSL, GCC 15.2) | PASS, no report |
| Dispatcher + serializer against a Python model, 200000 random requests | Identical |
| Mutation testing on isolated copies | 17 of 17 non-equivalent mutations detected |

The parser fuzz run does not feed the dispatcher. The dispatcher runs under the sanitizers
only through its unit tests and the integration test.

| Mutation | Detected by (examples) |
|---|---|
| SET_ANGLE range validation removed | `set_angle_rejects_above_180` |
| Servo invoked before validation | `set_angle_respects_configured_limits` |
| State updated despite rejection | `get_angle_tracks_last_accepted_request` |
| Current-angle check removed from SET_LIMITS | `set_limits_excluding_current_angle` |
| min == max rejected | `set_limits_equal` |
| Diagnostic byte order swapped | `get_status_little_endian` |
| Response bit omitted | 23 tests |
| CRC bytes reversed | `one_byte_payload` and 8 others |
| Output capacity check removed | `every_short_capacity_writes_nothing` |
| Incoming response answered | `incoming_responses_are_ignored`, `incoming_responses_do_not_loop` |
| Central length check removed | `wrong_lengths` |
| SET_LIMITS upper bound removed | `set_limits_above_180` |
| min committed before validation | `set_limits_reversed` |
| SET_LIMITS moves the servo | `set_limits_stores_without_moving` |
| Missing servo dependency accepted | `init_rejects_missing_dependencies` |
| Serializer length limit removed | `length_above_32_writes_nothing` |
| CRC skips the Length byte | `one_byte_payload` |
| `> 180` check removed from SET_ANGLE | **Survives: equivalent mutant.** The invariant keeps max <= 180, so the check cannot be reached through the API. Kept as a second line of defence. |

## Size

| Item | -O0 | -Os |
|---|---|---|
| `dispatcher.o` text (includes the 40-byte command table) | 844 | 444 bytes |
| `protocol.o` text | 272 | 98 bytes |
| Static RAM (`data` + `bss`) of both | 0 | 0 |

| RAM, ARM | Bytes |
|---|---|
| `DispatcherContext` (caller-owned) | 16 |
| `ProtocolPacket`, one each for request and response | 34 |
| Deepest dispatcher stack chain at -O0, without the injected callbacks | about 104 |

The firmware image is unchanged (text 1972): nothing calls these modules yet, so
`--gc-sections` removes them. The sizes are object files, not a linked increase.

## Design decisions and trade-offs

These are decisions, not measurements.

| Decision | Reason | Cost or limit |
|---|---|---|
| `static const` command table | ID, length and handler sit in one row; length is checked in one place | An indirect call; all handlers share one signature |
| ... instead of `switch` | A `switch` repeats the length check per case or needs a second table | The compiler checks a `switch` over an enum for missing cases; it cannot check the table |
| ... instead of direct index by ID | No gaps, no bounds arithmetic | Linear search, at most 5 comparisons |
| Injected servo and diagnostics callbacks | Host testable, no MMIO in protocol logic | Start-up code must wire them; `dispatcher_init()` can fail |
| Spy and stub as test doubles | The spy records calls, so "did not move" is checked, not assumed | Says nothing about the real driver or PWM |
| Reject, never clamp | No movement the host did not ask for | The host has to handle the error |
| Invariant `0 <= min <= angle <= max <= 180` | One rule that every state must satisfy; checked after each test | Holds only if nobody writes the context fields directly |
| Validate before commit | A rejected request leaves no partial state | None of note |
| Serialize byte by byte | Independent of padding and endianness; no `memcpy` in a `-nostdlib` link | More code than copying a struct |
| `ProtocolPacket` response, serialized separately | Dispatcher and wire format are tested on their own | An extra 34-byte object |
| Isolated tests and stateful sequences | Isolated tests locate a fault; sequences find faults that depend on history | A failed sequence step can hide later ones |

## Requirement coverage

| Requirements | Status |
|---|---|
| 010..014, 020..022, 030..033 | Verified on the host (014 also by review) |
| 040..042, 050, 051, 060, 070, 080..082 | Verified on the host, logical state only |
| 090..099, 100..102 | Verified on the host |
| 073 | Partial: dropped-byte counter wrap only |
| 083, 084, 094 (PWM output) | Partial: no servo call and default state after init verified; PWM and reset NOT RUN |
| 001..007 | NOT RUN (transport and host tool; 007 is shown for two queued frames only) |
| 071, 072 | NOT RUN (hardware and UART driver) |
| 074 | By review |

## Stage 7 integration work (not done)

- Feed the ring buffer from the USART2 ISR; run parser, dispatcher and serializer in the main loop.
- Add an accessor for `uart_error_count` and implement `read_diagnostics`.
- Pass `servo_set_angle` as `set_angle`, and command 135 at start-up (`main.c` already does).
- Transmit the serialized response over USART2.
- Provide a millisecond time source and call `parser_check_timeout()`.
- Decide how lost bytes and UART errors affect the parser (t34).
- Host protocol tool, recovery step, and the hardware tests TC-PROTO-015..019, 023, 026.
