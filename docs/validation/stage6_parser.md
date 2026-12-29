# Stage 6: CRC and packet parser - validation status

Date: 2026-12-29. Branch `ring-buffer`, working tree not committed. Host results only:
**nothing in this stage was run on the board.**

## What was built

| Area | Files |
|---|---|
| CRC-16/CCITT-FALSE, full-buffer and incremental | `firmware/drivers/crc16.c`, `firmware/include/crc16.h` |
| Packet parser | `firmware/drivers/parser.c`, `firmware/include/parser.h` |
| Framing constants | `firmware/include/protocol.h` |
| Unit tests | `tests/unit/test_crc16.c`, `tests/unit/test_parser.c` |

## Parser

States: `WAIT_AA` -> `WAIT_55` -> `READ_LENGTH` -> `READ_CMD` -> `READ_PAYLOAD` (skipped when
length is 0) -> `READ_CRC_LOW` -> `READ_CRC_HIGH` -> `WAIT_AA`.

`parser_feed_byte()` returns true only on the last byte of a frame with a correct CRC, and only
then writes the caller's `ProtocolPacket`. The caller owns that copy.

## Verified results

| Check | Result |
|---|---|
| `make clean`, `make`, `make test` (host gcc: MSYS2 UCRT64 16.2.0) | PASS, no compiler warnings |
| Unity: ring buffer / CRC / parser | 19 / 25 / 38, 0 failures |
| Python tests in `tests/unit` (not part of `make test`) | 22 PASS |
| `-Wpedantic -Wconversion -Wshadow -Werror`, ARM, `parser.c` and `crc16.c`, -O0/-Os/-O2 | PASS |

### Robustness checks

Not part of `make test`. Scripts, dependencies, commands and seeds:
[`tests/unit/robustness/`](../../tests/unit/robustness/README.md).

| Check | Result |
|---|---|
| Unity tests under GCC 15.2 ASan + UBSan (WSL Ubuntu) | PASS |
| CRC against `crc_hqx` and long division, 77,576 inputs | Identical |
| Random-input run under ASan + UBSan, 19.7 million bytes | No report |
| C parser against a separate Python model, 271,057 bytes, compared after every byte | Identical |
| Mutation testing on isolated copies of the sources | 15 of 15 detected |

| Mutation | Detected by (examples) |
|---|---|
| `length > 32` changed to `>= 32` | `test_max_payload_accepted` |
| Overlapping header handling broken | `test_overlapping_header` |
| Received CRC byte order swapped | `test_valid_ping` and 30 others |
| CRC validation skipped | `test_corrupted_crc_rejected_then_recovers`, `test_every_single_bit_flip_is_rejected` |
| Publish before the final byte | `test_valid_ping` and 28 others |
| Timeout `<` changed to `<=` | `test_timeout_at_threshold_drops_frame` |
| Timeout one millisecond early | `test_timeout_just_below_threshold_keeps_frame` |
| Restart on `AA 55` inside the payload | `test_header_inside_payload_does_not_restart` |
| Timeout not rollover safe | `test_timeout_across_timestamp_rollover` |
| Last byte time not updated | `test_slow_frame_within_inter_byte_limit` and others |
| Late byte not checked against the timeout | `test_late_byte_is_processed_as_new_input` |
| Rejected `0xAA` not reused | `test_rejected_length_0xAA_reused_as_header` |
| Stale payload bytes published | `test_no_stale_payload_after_longer_frame` |
| CRC not re-initialised per frame | `test_consecutive_frames` |
| Length byte left out of the CRC | `test_valid_ping` and 28 others |

## Size

| Item | Value |
|---|---|
| `parser.o` text, -O0 / -Os | 752 / 348 bytes |
| `crc16.o` text, -O0 / -Os | 160 / 66 bytes |
| `PacketParser` / `ProtocolPacket` RAM | 48 / 34 bytes |
| Firmware image | unchanged (text 1972): nothing calls the parser yet, `--gc-sections` removes it |

## Design trade-offs

| Decision | Reason | Cost |
|---|---|---|
| State machine fed one byte at a time, not blocking reception | No waiting; testable on the host; several instances possible | State has to be held between calls |
| Fixed 32-byte arrays, no `malloc` | Bounded memory, no allocator in a `-nostdlib` build | Every instance pays for the maximum size |
| Parser enforces only the general 32-byte limit | Framing stays independent of the command set | A wrong length for a command is found later, by the dispatcher |
| Incremental CRC | No second pass or second buffer | CRC work is spread over the calls; running value is kept in the parser |
| Caller receives a copy of the packet | A partial or rejected frame is never visible; no lifetime rule | Copy of 34 bytes per frame |
| Reset-and-search, no retrospective scan | Small and predictable; no buffer of consumed bytes | A bad frame can take the next one with it |
| 20 ms inter-byte timeout | Far above the 87 us byte time at 115200 8N1 | Not measured; host or USB pauses longer than this split a frame |
| Parser checks structure, dispatcher checks meaning | One responsibility each; arguments are judged in one place | A structurally valid but meaningless frame reaches the dispatcher |

## Known limitations

- A truncated frame, or a Length corrupted upwards, consumes following bytes until the CRC
  check fails or a gap reaches the timeout. A host that sends without gaps loses that data.
- Length is covered by the CRC, but a corrupted Length also moves where the CRC is read from,
  so the usual single-bit guarantee does not apply to it. The tests cover every bit of one frame.
- A CRC of 16 bits does not detect every multi-bit error.
- `AA 55` inside the bytes already consumed by a rejected frame is not found again.
- Timestamps must not go backwards. A `now_ms` older than the last byte looks like a very large
  elapsed time and drops the frame.
- Host tests say nothing about interrupt timing, real UART errors or stack use on the target.

## Stage 7 integration work (not done)

- Choose a millisecond time source. Prefer stamping bytes at arrival: a consumption-time stamp
  hides gaps when bytes queue in the ring buffer and can invent gaps when the main loop stalls.
- Call `parser_check_timeout()` with a time taken after the ring buffer is drained.
- Connect the USART2 ISR to the ring buffer and the ring buffer to the parser.
- Decide what a dropped byte or a UART error does to the parser (for example `parser_reset()`).
- Host tool and hardware tests. The dispatcher and serializer are now implemented, see
  [stage6_dispatcher.md](stage6_dispatcher.md).
