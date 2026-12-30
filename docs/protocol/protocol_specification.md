# Binary UART Protocol Specification v1.0

STM32 Bare-Metal Servo Controller, Stages 6 and 7.

| Item | Value |
|---|---|
| Specification version | 1.0 (REQ-PROTO-103..111 added for stage 7, REQ-PROTO-008 for the host recovery step) |
| Document status | Approved |
| Implementation status | **Implemented and validated on the board, with open items.** See [section 11](#11-implementation-status). |
| Date | 2026-12-28 |
| Last change | 2026-12-29: dispatcher and serializer implemented; added REQ-PROTO-100..102, TC-PROTO-028..031 and section 8.1. Stage 7: added section 5.2, REQ-PROTO-103..111, TC-PROTO-032..042; resolved the t34 item. Final validation: test and implementation status updated, no requirement changed. 2026-12-30: OQ-08 approved, REQ-PROTO-008 added |

"SHALL" marks a requirement. Text without a `REQ-PROTO` ID is explanation. Decisions and remaining open items are listed in [section 10](#10-decisions-open-items-and-assumptions). Anything still open is not part of the requirements.

## 1. Transport

| ID | Requirement |
|---|---|
| REQ-PROTO-001 | The protocol SHALL run over USART2 at 115200 baud, 8 data bits, no parity, 1 stop bit (8N1). |
| REQ-PROTO-002 | Communication SHALL be Stop-and-Wait: the host sends one request and waits for its response or a timeout before sending the next. |
| REQ-PROTO-003 | The host response timeout SHALL be 200 ms. This is an initial value. |
| REQ-PROTO-004 | v1.0 SHALL NOT retransmit automatically. |
| REQ-PROTO-005 | v1.0 SHALL NOT use sequence numbers. |
| REQ-PROTO-006 | After a response timeout, the host SHALL perform a deliberate recovery step before it resumes sending requests. |
| REQ-PROTO-007 | The device SHALL process valid packets even if the host does not follow Stop-and-Wait. Loss of information SHALL be handled by the recovery mechanism of section 5.2. |
| REQ-PROTO-008 | The recovery step of REQ-PROTO-006 SHALL be: (1) refuse new requests; (2) discard input until the line has been quiet for 250 ms, for at most about 2 s; (3) send one PING and require STATUS_OK, otherwise stay blocked. The failed request SHALL NOT be repeated. |

A 38-byte frame takes about 3.3 ms at 115200 8N1 (10 bits per byte), so the timeout is far longer than the wire time of a request and its response.

Without sequence numbers, a late response could otherwise be matched to a later request with the same ID. The quiet time of REQ-PROTO-008 is longer than the 200 ms response timeout and the 20 ms inter-byte timeout, so an old response or a partial frame is gone before the PING. A response later than that could still be mistaken for a new one. Whether the failed request was executed is unknown; the host can ask with GET_ANGLE or GET_STATUS.

## 2. Packet format

```text
+------+------+--------+------------+-----------------+--------+--------+
| 0xAA | 0x55 | Length | Command ID | Payload (0..32) | CRC lo | CRC hi |
+------+------+--------+------------+-----------------+--------+--------+
              |<------------- CRC coverage ---------->|
```

| Offset | Size (bytes) | Field | Description |
|---|---|---|---|
| 0 | 1 | Header 0 | `0xAA` |
| 1 | 1 | Header 1 | `0x55` |
| 2 | 1 | Length | Payload length `N`, 0..32 |
| 3 | 1 | Command ID | Request or response ID |
| 4 | N | Payload | Command-specific |
| 4 + N | 2 | CRC | CRC-16/CCITT-FALSE, little endian |

Total size is `6 + N` bytes.

| ID | Requirement |
|---|---|
| REQ-PROTO-010 | Every packet SHALL start with the two header bytes `0xAA`, `0x55`, in that order. |
| REQ-PROTO-011 | Length SHALL hold the number of payload bytes only. |
| REQ-PROTO-012 | The payload SHALL be 0 to 32 bytes, so a packet is 6 to 38 bytes. |
| REQ-PROTO-013 | Multi-byte numeric fields, including the CRC, SHALL be little endian. |
| REQ-PROTO-014 | Serialization and deserialization SHALL be explicit, byte by byte. The wire format SHALL NOT depend on native struct layout, padding or host endianness. |

## 3. CRC

| Parameter | Value |
|---|---|
| Name | CRC-16/CCITT-FALSE (catalogued as CRC-16/IBM-3740) |
| Width | 16 |
| Polynomial | `0x1021` |
| Initial value | `0xFFFF` |
| Input reflected | No |
| Output reflected | No |
| Final XOR | `0x0000` |
| Check value, ASCII `"123456789"` | `0x29B1` |

Verified on 2026-12-28 against the [CRC RevEng catalogue](https://reveng.sourceforge.io/crc-catalogue/16.htm), and the check value was reproduced with two independent computations (a bit-wise implementation and Python `binascii.crc_hqx` with initial value `0xFFFF`).

The name "CRC-CCITT" alone is ambiguous: KERMIT and XMODEM use the same polynomial with different parameters and give different results.

| ID | Requirement |
|---|---|
| REQ-PROTO-020 | The CRC SHALL use the parameters in the table above. |
| REQ-PROTO-021 | The CRC SHALL cover Length, Command ID and Payload, in wire order. It SHALL NOT cover the header or the CRC field. |
| REQ-PROTO-022 | The CRC SHALL be transmitted low byte first. |

## 4. Commands and status codes

### 4.1 Commands

| Command ID | Response ID | Command | Request payload | Successful response payload |
|---|---|---|---|---|
| `0x01` | `0x81` | SET_ANGLE | 1 byte | 1 byte |
| `0x02` | `0x82` | GET_ANGLE | 0 bytes | 2 bytes |
| `0x03` | `0x83` | PING | 0 bytes | 1 byte |
| `0x04` | `0x84` | GET_STATUS | 0 bytes | 11 bytes |
| `0x05` | `0x85` | SET_LIMITS | 2 bytes | 1 byte |

| ID | Requirement |
|---|---|
| REQ-PROTO-030 | The response ID SHALL be `Command ID OR 0x80`. |
| REQ-PROTO-031 | The first byte of every response payload SHALL be a status code. |
| REQ-PROTO-032 | An error response payload SHALL contain the status byte only. |
| REQ-PROTO-033 | Successful responses SHALL have the payload lengths in the table above. |

### 4.2 Status codes

| Code | Name | Meaning |
|---|---|---|
| `0x00` | STATUS_OK | Command accepted |
| `0x01` | STATUS_UNKNOWN_CMD | Command ID not supported |
| `0x02` | STATUS_INVALID_LENGTH | Payload length wrong for this command |
| `0x03` | STATUS_OUT_OF_RANGE | Value outside the permitted range, including invalid limits |
| `0x04` | STATUS_INVALID_STATE | Command not permitted in the current state: new limits exclude the current requested angle |

### 4.3 SET_ANGLE (`0x01`)

| Direction | Offset | Field | Type |
|---|---|---|---|
| Request | 0 | Angle, degrees | `uint8_t` |
| Response | 0 | Status | `uint8_t` |

| ID | Requirement |
|---|---|
| REQ-PROTO-040 | The angle SHALL be absolute, in degrees. |
| REQ-PROTO-041 | An angle outside the configured limits SHALL be rejected with STATUS_OUT_OF_RANGE. |
| REQ-PROTO-042 | A rejected SET_ANGLE SHALL NOT change servo control state (see REQ-PROTO-094). |

The existing `servo_set_angle()` silently clamps values of 180 and above. The range check therefore has to happen before the driver is called.

### 4.4 GET_ANGLE (`0x02`)

| Direction | Offset | Field | Type |
|---|---|---|---|
| Response | 0 | Status | `uint8_t` |
| Response | 1 | Angle, degrees | `uint8_t` |

| ID | Requirement |
|---|---|
| REQ-PROTO-050 | GET_ANGLE SHALL return the last requested valid angle. |
| REQ-PROTO-051 | After a controller reset and before any accepted SET_ANGLE, the current requested angle SHALL be 135 degrees, and GET_ANGLE SHALL return 135. |

The value is **not** a measurement of the physical position. The system has no position feedback.

### 4.5 PING (`0x03`)

| ID | Requirement |
|---|---|
| REQ-PROTO-060 | PING SHALL return STATUS_OK. |

### 4.6 GET_STATUS (`0x04`)

Successful response payload, 11 bytes:

| Offset | Size | Field | Type |
|---|---|---|---|
| 0 | 1 | Status | `uint8_t` |
| 1 | 1 | Minimum angle | `uint8_t` |
| 2 | 1 | Maximum angle | `uint8_t` |
| 3 | 4 | Dropped bytes | `uint32_t`, little endian |
| 7 | 4 | UART error count | `uint32_t`, little endian |

| ID | Requirement |
|---|---|
| REQ-PROTO-070 | A successful GET_STATUS response SHALL use the layout above. |
| REQ-PROTO-071 | The dropped-byte and UART error counters SHALL reset to zero when the controller resets. |
| REQ-PROTO-072 | The UART error count SHALL keep the existing driver semantics: it increases by one for each USART2 interrupt that reports one or more of PE, FE, NF or ORE. |
| REQ-PROTO-073 | Both counters are `uint32_t` and MAY wrap around naturally from `0xFFFFFFFF` to 0. |
| REQ-PROTO-074 | v1.0 SHALL NOT add other diagnostic counters. CRC failures and rejected lengths are not counted. |

The `uint32_t` fields sit at unaligned offsets, which is one reason for REQ-PROTO-014.

### 4.7 SET_LIMITS (`0x05`)

| Direction | Offset | Field | Type |
|---|---|---|---|
| Request | 0 | Minimum angle, degrees | `uint8_t` |
| Request | 1 | Maximum angle, degrees | `uint8_t` |
| Response | 0 | Status | `uint8_t` |

| ID | Requirement |
|---|---|
| REQ-PROTO-080 | The default logical limits SHALL be 0 to 180 degrees. |
| REQ-PROTO-081 | SET_LIMITS with min > max, or with either value above 180, SHALL be rejected with STATUS_OUT_OF_RANGE. min == max is valid. |
| REQ-PROTO-082 | Otherwise valid limits that exclude the current requested angle SHALL be rejected with STATUS_INVALID_STATE. |
| REQ-PROTO-083 | SET_LIMITS SHALL NOT cause servo movement. |
| REQ-PROTO-084 | Limits SHALL be held in RAM only and are not persistent. |

Values are checked before state: a request that is both invalid and excludes the current angle returns STATUS_OUT_OF_RANGE. A range with min == max is therefore accepted only if it equals the current requested angle. The rule in REQ-PROTO-082 also applies to the initial angle of 135.

Software limits do not replace mechanical calibration. A value inside 0..180 can still drive a particular SG90 into its end stop.

## 5. Error handling

| ID | Requirement |
|---|---|
| REQ-PROTO-090 | A packet with an invalid CRC SHALL be discarded without a response. |
| REQ-PROTO-091 | A Length above 32 SHALL cause the packet to be rejected without a response, and the parser to resynchronize. |
| REQ-PROTO-092 | A valid packet with an unknown command ID that has bit 7 clear SHALL get an error response (STATUS_UNKNOWN_CMD). |
| REQ-PROTO-093 | A valid packet with the wrong length for its command SHALL get an error response (STATUS_INVALID_LENGTH). |
| REQ-PROTO-094 | A rejected command SHALL NOT change servo control state (requested angle, limits, PWM output). Diagnostic counters MAY change. |
| REQ-PROTO-095 | The device SHALL ignore an incoming packet whose Command ID has bit 7 set: no response and no change to servo control state. |

| ID | Requirement |
|---|---|
| REQ-PROTO-096 | The parser SHALL discard a partial frame when the time since its last byte reaches the inter-byte timeout. The initial value is 20 ms and SHALL be configurable. It is not a measured value. |
| REQ-PROTO-097 | Recovery SHALL be reset-and-search. Consumed bytes are not rescanned. A byte that causes a rejection and equals `0xAA` SHALL be kept as a possible first header byte. |
| REQ-PROTO-098 | While searching, a repeated `0xAA` SHALL NOT lose the header (`AA AA 55` is accepted). |
| REQ-PROTO-099 | `AA 55` inside a frame in progress SHALL NOT restart parsing. |

A corrupted or truncated frame can therefore cause the following frame to be consumed and lost before the parser recovers.

A host timeout does **not** prove that the command was not executed: the response itself may have been lost or corrupted. Parser recovery is defined by REQ-PROTO-096..099.

```mermaid
flowchart TD
    A[Wait for 0xAA 0x55] --> B[Read Length]
    B --> C{Length <= 32?}
    C -- No --> R[Reject and resynchronize] --> A
    C -- Yes --> D[Read Command ID, Payload, CRC]
    D --> E{CRC valid?}
    E -- No --> F[Discard, no response] --> A
    E -- Yes --> B7{Command ID bit 7 set?}
    B7 -- Yes --> IG[Ignore, no response] --> A
    B7 -- No --> G{Command known?}
    G -- No --> H[Respond STATUS_UNKNOWN_CMD] --> A
    G -- Yes --> I{Length correct?}
    I -- No --> J[Respond STATUS_INVALID_LENGTH] --> A
    I -- Yes --> K{Values and state valid?}
    K -- No --> L[Respond error status, no control state change] --> A
    K -- Yes --> M[Execute and respond STATUS_OK] --> A
```

### 5.1 Implementation contract

| ID | Requirement |
|---|---|
| REQ-PROTO-100 | Serialization SHALL fail, returning 0 and leaving the output buffer unchanged, when the payload length exceeds 32, the capacity is too small or an argument is NULL. |
| REQ-PROTO-101 | The dispatcher SHALL NOT report success when a required dependency (servo command or diagnostics) is missing: it produces no response and changes nothing. |
| REQ-PROTO-102 | After initialization and after every processed request, `0 <= min <= requested angle <= max <= 180` SHALL hold. All values SHALL be validated before any of them is changed. Rejected values SHALL NOT be clamped. |

### 5.2 Reception timing and data loss

| ID | Requirement |
|---|---|
| REQ-PROTO-103 | Each received byte SHALL be stored with its reception time, taken in the RX interrupt from a 1 ms time base. The inter-byte timeout SHALL be judged on reception times, not processing times. |
| REQ-PROTO-104 | All pending bytes SHALL be processed before an idle timeout is applied. "No byte pending" and the current time SHALL be sampled together with interrupts masked. |
| REQ-PROTO-105 | Bytes received with PE, FE, NF or ORE SHALL NOT be queued. |
| REQ-PROTO-106 | On a change of the dropped-byte counter or the UART error counter, the device SHALL discard all pending bytes and reset the parser. It SHALL NOT clear the counters or reinitialize the ring buffer. |
| REQ-PROTO-107 | The counters SHALL be read and the pending bytes discarded in one critical section that restores the previous PRIMASK value. |
| REQ-PROTO-108 | A completed packet SHALL be dispatched only if both counters are unchanged at the check that follows its last byte (the acceptance point). Otherwise it SHALL be dropped without a response. Loss after the acceptance point SHALL NOT revoke it. |
| REQ-PROTO-109 | Reception interrupts SHALL stay enabled while a response is transmitted. |
| REQ-PROTO-110 | The first PWM pulse after reset SHALL correspond to the initial requested angle of 135 degrees. |
| REQ-PROTO-111 | The time base SHALL tick every 1 ms, and time comparisons SHALL stay correct across `uint32_t` wrap-around. |

The loss check is conservative. The counters do not say where in the byte stream the loss happened, so a complete packet that was received before the loss, and not yet accepted, is dropped too. A Stop-and-Wait host sees a timeout.

With a 1 ms time base a real gap of just over 19 ms can already count as 20 ms.

## 6. Sequence diagrams

### 6.1 Successful request

```mermaid
sequenceDiagram
    participant H as Host
    participant D as Device
    H->>D: SET_ANGLE (0x01), 90
    Note over D: CRC, length and range checks pass
    D->>D: Apply angle
    D-->>H: 0x81, STATUS_OK
```

### 6.2 Rejected request

```mermaid
sequenceDiagram
    participant H as Host
    participant D as Device
    H->>D: SET_ANGLE (0x01), 200
    Note over D: Outside limits, servo control state unchanged
    D-->>H: 0x81, STATUS_OUT_OF_RANGE
```

### 6.3 Corrupted request

```mermaid
sequenceDiagram
    participant H as Host
    participant D as Device
    H->>D: Request with a bad CRC
    Note over D: Discard, send nothing
    Note over H: 200 ms timeout, no automatic retransmission
    Note over H: Deliberate recovery before the next request
```

### 6.4 Lost response

```mermaid
sequenceDiagram
    participant H as Host
    participant D as Device
    H->>D: SET_ANGLE (0x01), 45
    D->>D: Apply angle
    D--xH: Response lost
    Note over H: Timeout. The command WAS executed
    Note over H: Deliberate recovery before the next request
    H->>D: GET_ANGLE (0x02)
    D-->>H: 0x82, STATUS_OK, 45
```

The recovery step is required (REQ-PROTO-006); its details are not yet defined. The GET_ANGLE step shows one way a host can find out what happened and is not required behavior.

## 7. Example frames

Generated by script. The length and CRC of all 14 frames were independently verified. Use them as known-answer vectors.

| Case | Bytes (hex) |
|---|---|
| PING request | `AA 55 00 03 6C 2D` |
| PING response, OK | `AA 55 01 83 00 67 B5` |
| SET_ANGLE 90 request | `AA 55 01 01 5A 22 33` |
| SET_ANGLE response, OK | `AA 55 01 81 00 05 D3` |
| SET_ANGLE 200 request | `AA 55 01 01 C8 D9 90` |
| SET_ANGLE response, OUT_OF_RANGE | `AA 55 01 81 03 66 E3` |
| GET_ANGLE request | `AA 55 00 02 4D 3D` |
| GET_ANGLE response, OK, 90 | `AA 55 02 82 00 5A 2D C7` |
| GET_STATUS request | `AA 55 00 04 8B 5D` |
| GET_STATUS response, OK, limits 0..180, 5 dropped, 1 UART error | `AA 55 0B 84 00 00 B4 05 00 00 00 01 00 00 00 D3 A2` |
| SET_LIMITS 30..150 request | `AA 55 02 05 1E 96 5B 41` |
| SET_LIMITS response, OK | `AA 55 01 85 00 C1 1F` |
| Unknown command `0x10` request | `AA 55 00 10 3E 0F` |
| Unknown command response | `AA 55 01 90 01 66 F3` |

## 8. Architecture

```mermaid
flowchart LR
    Host((Host)) -->|USART2 RX| ISR[UART ISR]
    ISR --> RB[ring_buffer]
    RB --> P[parser]
    P --> C[crc16]
    P --> D[dispatcher]
    D --> S[servo driver]
    D --> PR[protocol: serialize]
    PR --> C
    PR --> TX[UART TX]
    TX -->|USART2 TX| Host
```

| Module | Proposed responsibility | Exists |
|---|---|---|
| `protocol.h` / `protocol.c` | Constants, IDs, status codes, packet type, serialization | Yes |
| `parser.h` / `parser.c` | Byte stream to validated packets, resynchronization | Yes |
| `dispatcher.h` / `dispatcher.c` | Command validation and execution, response content, logical state | Yes |
| `app.h` / `app.c` | Main-loop processing, loss recovery, idle timeout | Yes |
| `systick.h` / `systick.c` | 1 ms time base | Yes |
| `critical.h` / `critical.c` | PRIMASK save and restore | Yes |
| `crc16.h` / `crc16.c` | CRC-16/CCITT-FALSE | Yes |
| `ring_buffer` | Time-stamped RX queue between ISR and main loop, dropped-byte counter | Yes |
| `uart` | USART2 driver, RX interrupt, blocking TX | Yes |

### 8.1 Dispatcher interface

The diagram shows the data flow. In code the dispatcher does not call the servo driver or the serializer: the servo command and the diagnostic reader are injected function pointers, and `dispatcher_handle()` returns a packet that the caller serializes and transmits.

| Result of `dispatcher_handle()` | Meaning | Caller action |
|---|---|---|
| `DISPATCH_RESPONSE` | A reply was produced, with STATUS_OK or an error status | Serialize and send |
| `DISPATCH_IGNORED` | Incoming response ID (REQ-PROTO-095) | Send nothing |
| `DISPATCH_ERROR` | NULL or aliased argument, or missing dependency | Send nothing; this is a firmware defect |

`dispatcher_init()` sets the logical state (135, 0..180) and does **not** command the servo. Start-up code has to put the servo at 135 itself.

## 9. Preliminary validation test matrix

Status on 2026-12-29 (details in the [dispatcher report](../validation/stage6_dispatcher.md) and the [parser report](../validation/stage6_parser.md)). Host results: TC-PROTO-001..014, 020..022 and 027..031 PASS. TC-PROTO-025 is PARTIAL (dropped-byte wrap covered; the UART error counter wrap is not). TC-PROTO-024 PASS since stage 7 (`test_uart.c`). HW tests 015..019, 023 and 026 PASS on the board; 026 used the recovery procedure now approved as REQ-PROTO-008. Results and traceability: [final validation report](../validation/final_validation_report.md). "Host" means a host-based test, "HW" means on the board.

| Test ID | Level | Stimulus | Expected result | Requirements |
|---|---|---|---|---|
| TC-PROTO-001 | Host | CRC of `"123456789"` | `0x29B1` | 020 |
| TC-PROTO-002 | Host | Parse and serialize the section 7 frames | Exact byte match | 010, 011, 013, 021, 022, 030, 033 |
| TC-PROTO-003 | Host | Parser level: payload of 0 and of 32 bytes | Both framed correctly | 012 |
| TC-PROTO-004 | Host | Length 33 and 255 | Rejected without a response, next valid packet accepted | 091 |
| TC-PROTO-005 | Host | One flipped bit in Length, ID, payload, CRC | No response, no control state change | 090, 094 |
| TC-PROTO-006 | Host | Noise before a valid packet | Packet accepted | 010 |
| TC-PROTO-007 | Host | Valid packet, unknown ID with bit 7 clear | STATUS_UNKNOWN_CMD | 032, 092 |
| TC-PROTO-008 | Host | Each command with a wrong length | STATUS_INVALID_LENGTH, no control state change | 032, 093, 094 |
| TC-PROTO-009 | Host | SET_ANGLE at min, max, min-1, max+1 (where representable) | Inside accepted, outside rejected with STATUS_OUT_OF_RANGE, control state unchanged on reject | 040, 041, 042, 094 |
| TC-PROTO-010 | Host | GET_ANGLE after accepted then rejected SET_ANGLE | Returns the accepted value | 050, 094 |
| TC-PROTO-011 | Host | PING | STATUS_OK | 031, 060 |
| TC-PROTO-012 | Host | GET_STATUS with known counter values above 255 | Exact 11-byte little-endian layout | 013, 014, 070 |
| TC-PROTO-013 | Host | GET_STATUS before any SET_LIMITS | Limits 0 and 180 | 080 |
| TC-PROTO-014 | Host | SET_LIMITS: (a) min > max, (b) min or max 181, (c) valid range excluding the current angle, (d) invalid range that also excludes it | (a), (b), (d): STATUS_OUT_OF_RANGE. (c): STATUS_INVALID_STATE. Old limits and angle kept | 032, 081, 082, 094 |
| TC-PROTO-015 | HW | Accepted SET_LIMITS with PWM captured | Pulse width unchanged | 083 |
| TC-PROTO-016 | HW | SET_LIMITS, reset, GET_STATUS | Default limits restored | 084 |
| TC-PROTO-017 | HW | SET_ANGLE with PWM captured | Pulse matches angle; unchanged after a rejected request | 040, 042 |
| TC-PROTO-018 | HW | Round trip of every command at 115200 8N1 | Response within 200 ms | 001, 003 |
| TC-PROTO-019 | HW | Host tool with a corrupted request | Times out, sends no retry | 002, 004, 090 |
| TC-PROTO-020 | Host | SET_LIMITS with min == max equal to the current angle; separately, a range with max = 180 that contains it | STATUS_OK, limits stored | 081, 082 |
| TC-PROTO-021 | Host | After reset: GET_ANGLE, then SET_LIMITS excluding 135 | GET_ANGLE returns 135; SET_LIMITS returns STATUS_INVALID_STATE | 051, 082 |
| TC-PROTO-022 | Host | Valid packets with IDs `0x81`, `0x85` and `0x90`, including a wrong length | No response, no control state change | 095 |
| TC-PROTO-023 | HW | Make the counters non-zero, reset, GET_STATUS | Both counters are 0 | 071 |
| TC-PROTO-024 | Host | One simulated UART interrupt with several error flags set | UART error count increases by exactly 1 | 072 |
| TC-PROTO-025 | Host | Each counter preset to `0xFFFFFFFF`, then one more event | Counter reads 0 | 073 |
| TC-PROTO-026 | HW | Force a response timeout in the host tool | No further request is sent before the recovery step of REQ-PROTO-008 | 003, 006, 008 |
| TC-PROTO-027 | Host | Two valid packets back to back without waiting for a response | Both processed in order (overflow cases: after t34) | 007 |
| TC-PROTO-028 | Host | Serializer: payload 0, 1, 32; exact and short capacity; length above 32; NULL | Exact frame, or 0 with the buffer unchanged | 012, 014, 022, 100 |
| TC-PROTO-029 | Host | Initialize without the servo command or without diagnostics | Initialization fails; requests produce no response | 101 |
| TC-PROTO-030 | Host | Two dispatcher contexts | Changes in one do not affect the other | 102 |
| TC-PROTO-031 | Host | Stateful command sequence through ring buffer, parser, dispatcher and serializer | Exact response bytes and state after each step | 041, 050, 070, 081, 102 |

Stage 7 tests, status on 2026-12-29. Host tests run the real application layer, UART interrupt body, ring buffer and protocol modules; the registers, clock, servo, transmitter and interrupt masking are test doubles.

| Test ID | Level | Stimulus | Expected result | Requirements | Status |
|---|---|---|---|---|---|
| TC-PROTO-032 | Host | Bytes received at chosen times, processed much later | Judged by reception times | 103 | PASS |
| TC-PROTO-033 | Host | Gap of 19 and 20 ms, idle and between queued bytes, also across counter wrap | 19 ms kept, 20 ms dropped | 096, 103, 111 | PASS |
| TC-PROTO-034 | Host | Byte arriving just before the idle snapshot | Frame kept and answered | 104 | PASS |
| TC-PROTO-035 | Host | Interrupt body with each error flag | Nothing queued, count +1 per interrupt | 072, 105 | PASS |
| TC-PROTO-036 | Host | UART error or ring overflow with a frame pending or partly parsed | Discarded, counters kept, next PING answered | 106 | PASS |
| TC-PROTO-037 | Host | Error injected between the last byte and the acceptance check; during transmission | First: no response, no servo call. Second: the accepted packet is answered | 108 | PASS |
| TC-PROTO-038 | Host | `app_poll()` entered with interrupts already masked | Still masked afterwards | 107 | PASS |
| TC-PROTO-039 | Host | PING received while a response is being sent | Both answered | 109 | PASS |
| TC-PROTO-040 | Host | Start-up PWM configuration on a register block in RAM; no request yet | CCR1 = 1750, no servo call, GET_ANGLE = 135 | 051, 110 | PASS |
| TC-PROTO-041 | Host | SysTick configuration at 16 MHz | Reload 15999, processor clock, interrupt enabled | 111 | PASS |
| TC-PROTO-042 | HW | Logic analyzer on PA6 from reset | First pulse 1.75 ms | 110 | NOT RUN |

REQ-PROTO-005 and REQ-PROTO-014 are also checked by review. REQ-PROTO-074 is checked by review only.

## 10. Decisions, open items and assumptions

### 10.1 Resolved questions

| ID | Decision | Requirements |
|---|---|---|
| OQ-01 | min == max is valid. min > max or a value above 180 returns STATUS_OUT_OF_RANGE. | 081 |
| OQ-02 | New limits that exclude the current requested angle return STATUS_INVALID_STATE. | 082 |
| OQ-03 | The case in OQ-02 is the STATUS_INVALID_STATE trigger in v1.0. | 082 |
| OQ-04 | The initial requested angle, as reported, is 135 degrees. | 051 |
| OQ-05 | An illegal packet length is rejected without a response. | 091 |
| OQ-08 | After a timeout, a deliberate recovery step is required before requests resume. The step is quiet line, then PING (approved 2026-12-30). | 006, 008 |
| OQ-09 | Incoming packets with Command ID bit 7 set are ignored. | 095 |
| OQ-10 | Counters reset on controller reset, the existing UART error counter semantics are kept, and natural `uint32_t` wrap-around is allowed. | 071, 072, 073 |
| OQ-11 | No additional diagnostic counters in v1.0. | 074 |
| OQ-12 | The maximum length is tested at parser level. | 012 |
| OQ-13 | Valid packets are processed. Loss of information is handled by the recovery mechanism of t34. | 007 |
| OQ-13 (t34) | Lost bytes and UART errors discard pending data and reset the parser (section 5.2). | 105..108 |
| OQ-06 | Reset-and-search recovery. A header inside a frame in progress does not restart parsing. `AA AA 55` keeps the header. | 097, 098, 099 |
| OQ-07 | There is an inter-byte timeout, initially 20 ms. | 096 |

### 10.2 Open items

None.

### 10.3 Assumptions

Assumptions made while writing this document:

- A-01: Status names map to the errors by meaning: unknown command to `0x01`, wrong length to `0x02`, angle out of limits to `0x03`.
- A-02: Check order is CRC, then Command ID bit 7, then whether the command is known, then length, then values, then state. An unknown command has no expected length, so it always yields STATUS_UNKNOWN_CMD.
- A-03: An angle unit is one degree, carried as an unsigned byte.

## 11. Implementation status

State on 2026-12-29. Details: [final validation report](../validation/final_validation_report.md).

| Item | Status |
|---|---|
| USART2 configuration, 115200 8N1 | Implemented. TC-011..019 PASS on the board. |
| RX interrupt to ring buffer, error counter and accessor | Implemented. Overrun and framing errors verified on the board; parity and noise errors on the host only. |
| Application layer, time base, loss recovery, blocking TX | Implemented. Exercised on the board; the race conditions of section 5.2 are verified on the host only. |
| Servo PWM | Pulse widths and frequency PASS on the board. The first pulse after reset (TC-PROTO-042) is NOT RUN. |
| Host protocol tool | Implemented (`tools/hostproto/`), used on the board. |
| Hardware test runner | `tests/hardware/run_protocol_tests.py`, see the [test plan](../validation/stage7_hardware_test_plan.md). Used on the board. |
| Tests TC-PROTO-001..042 | See the status notes in section 9. |
