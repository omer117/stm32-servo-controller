# Stage 7 protocol tests

- Run (UTC): 20261230T081400Z
- Target: board, serial COM3
- git_rev: 1b5a952
- git_dirty: False
- elf: build/firmware.elf
- elf_sha256: 53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678
- tools: GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3
- analyzer: FX2 / fx2lafw, D0 = PA6
- host: Windows-11-10.0.26300-SP0
- image_check: flash identical to ELF (gdb compare-sections)

| Test ID | Requirements | Equipment | Verdict | Title | Reason |
|---|---|---|---|---|---|
| TC-PROTO-016 | 084 | nucleo | **PASS** | Limits are not persistent |  |
| TC-PROTO-018 | 001, 003, 030..033 | nucleo | **PASS** | Round trip of every command |  |
| TC-PROTO-019 | 002, 004, 090 | nucleo | **PASS** | Corrupted request |  |
| TC-PROTO-023 | 071 | nucleo | **PASS** | Counters are zero after reset |  |
| TC-PROTO-026 | 003, 006, 096 | nucleo | **PASS** | Host recovery after a timeout |  |
| HW-7-02 | 072, 105 | nucleo | **PASS** | UART error counting and recovery |  |
| HW-7-03 | 007, 070 | nucleo | **PASS** | Ring buffer overflow and recovery |  |
| HW-7-04 | 096, 103 | nucleo | **PASS** | Inter-byte timeout |  |
| HW-7-05 | 002, 003, 109 | nucleo | **PASS** | Continuous Stop-and-Wait traffic |  |
| HW-7-01 | 111 | nucleo | **PASS** | SysTick period |  |
| HW-7-06 | - | nucleo | **PASS** | Stack high-water mark |  |
| HW-7-09 | 041, 042, 081, 082, 092..095 | nucleo | **PASS** | Rejected requests and angle limits |  |
| TC-PROTO-015 | 083 | analyzer | **NOT RUN** | SET_LIMITS does not move the servo | OSError: exception: access violation writing 0x0000000000000024 |
| TC-PROTO-017 | 040, 042 | analyzer | **NOT RUN** | SET_ANGLE drives the PWM | CaptureError: analyzer not found/openable (VID:PID 0925:3881, 1d50:608c). Check USB, the WinUSB driver and that fx2lafw firmware is loaded; close PulseView if it holds the device. |
| HW-7-10 | 041, 081, 082, 090, 093, 094 | analyzer | **NOT RUN** | Limits and rejected requests leave the PWM unchanged | CaptureError: analyzer not found/openable (VID:PID 0925:3881, 1d50:608c). Check USB, the WinUSB driver and that fx2lafw firmware is loaded; close PulseView if it holds the device. |

## Checks

| Test ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| TC-PROTO-016 | SET_LIMITS status | 0 | 0 | ok |
| TC-PROTO-016 | limits before reset | (45, 150) | (45, 150) | ok |
| TC-PROTO-016 | limits after reset | (0, 180) | (0, 180) | ok |
| TC-PROTO-018 | PING bytes | aa 55 01 83 00 67 b5 | aa 55 01 83 00 67 b5 | ok |
| TC-PROTO-018 | PING latency | < 200 ms | 2.7 ms | ok |
| TC-PROTO-018 | GET_ANGLE bytes | aa 55 02 82 00 87 fd dd | aa 55 02 82 00 87 fd dd | ok |
| TC-PROTO-018 | GET_ANGLE latency | < 200 ms | 3.6 ms | ok |
| TC-PROTO-018 | SET_ANGLE 90 bytes | aa 55 01 81 00 05 d3 | aa 55 01 81 00 05 d3 | ok |
| TC-PROTO-018 | SET_ANGLE 90 latency | < 200 ms | 3.0 ms | ok |
| TC-PROTO-018 | GET_ANGLE bytes | aa 55 02 82 00 5a 2d c7 | aa 55 02 82 00 5a 2d c7 | ok |
| TC-PROTO-018 | GET_ANGLE latency | < 200 ms | 2.0 ms | ok |
| TC-PROTO-018 | SET_LIMITS 45..135 bytes | aa 55 01 85 00 c1 1f | aa 55 01 85 00 c1 1f | ok |
| TC-PROTO-018 | SET_LIMITS 45..135 latency | < 200 ms | 3.7 ms | ok |
| TC-PROTO-018 | SET_ANGLE 150 bytes | aa 55 01 81 03 66 e3 | aa 55 01 81 03 66 e3 | ok |
| TC-PROTO-018 | SET_ANGLE 150 latency | < 200 ms | 3.2 ms | ok |
| TC-PROTO-018 | unknown 0x10 bytes | aa 55 01 90 01 66 f3 | aa 55 01 90 01 66 f3 | ok |
| TC-PROTO-018 | unknown 0x10 latency | < 200 ms | 3.7 ms | ok |
| TC-PROTO-018 | GET_STATUS limits | (45, 135) | (45, 135) | ok |
| TC-PROTO-018 | GET_STATUS counters | (0, 0) | (0, 0) | ok |
| TC-PROTO-019 | request times out | True | True | ok |
| TC-PROTO-019 | angle | 135 | 135 | ok |
| TC-PROTO-023 | counters before reset | both > 0 | (41, 1) | ok |
| TC-PROTO-023 | counters after reset | (0, 0) | (0, 0) | ok |
| TC-PROTO-026 | half a frame times out | True | True | ok |
| TC-PROTO-026 | request refused before recovery | True | True | ok |
| TC-PROTO-026 | PING after recovery | 0 | 0 | ok |
| TC-PROTO-026 | angle unchanged | 135 | 135 | ok |
| HW-7-02 | PING after the error | 0 | 0 | ok |
| HW-7-02 | UART error count increase | 1 | 1 | ok |
| HW-7-02 | angle | 135 | 135 | ok |
| HW-7-03 | responses | < 60 | 21 | ok |
| HW-7-03 | dropped bytes | > 0 | 41 | ok |
| HW-7-03 | PING | 0 | 0 | ok |
| HW-7-04 | split by 5 ms | aa 55 01 83 00 67 b5 | aa 55 01 83 00 67 b5 | ok |
| HW-7-04 | split by 100 ms |  |  | ok |
| HW-7-04 | PING | 0 | 0 | ok |
| HW-7-05 | failed requests | 0 | 0 | ok |
| HW-7-05 | worst latency | < 200 ms | 5.5 ms | ok |
| HW-7-05 | counters | (0, 0) | (0, 0) | ok |
| HW-7-01 | ticks per second | 1000 +/- 15 | 998.6 | ok |
| HW-7-06 | stack bytes used | <= 356 | 348 | ok |
| HW-7-09 | SET_ANGLE 90 | 0 | 0 | ok |
| HW-7-09 | SET_LIMITS 60..120 | 0 | 0 | ok |
| HW-7-09 | SET_ANGLE 60 status | 0 | 0 | ok |
| HW-7-09 | SET_ANGLE 120 status | 0 | 0 | ok |
| HW-7-09 | SET_ANGLE 59 status | 3 | 3 | ok |
| HW-7-09 | SET_ANGLE 121 status | 3 | 3 | ok |
| HW-7-09 | SET_ANGLE 181 status | 3 | 3 | ok |
| HW-7-09 | SET_ANGLE 255 status | 3 | 3 | ok |
| HW-7-09 | SET_LIMITS 100..90 status | 3 | 3 | ok |
| HW-7-09 | SET_LIMITS 0..181 status | 3 | 3 | ok |
| HW-7-09 | SET_LIMITS 60..100 status | 4 | 4 | ok |
| HW-7-09 | SET_ANGLE without payload status | 2 | 2 | ok |
| HW-7-09 | SET_ANGLE with 2 bytes status | 2 | 2 | ok |
| HW-7-09 | SET_LIMITS with 1 byte status | 2 | 2 | ok |
| HW-7-09 | PING with 1 byte status | 2 | 2 | ok |
| HW-7-09 | unknown 0x7F status | 1 | 1 | ok |
| HW-7-09 | response ID 0x81 gets no answer |  |  | ok |
| HW-7-09 | angle after rejections | 120 | 120 | ok |
| HW-7-09 | limits after rejections | (60, 120) | (60, 120) | ok |
| TC-PROTO-015 | SET_ANGLE status | 0 | 0 | ok |
| TC-PROTO-017 | SET_ANGLE 45 status | 0 | 0 | ok |
| HW-7-10 | SET_ANGLE 90 | 0 | 0 | ok |
| HW-7-10 | SET_LIMITS 60..120 | 0 | 0 | ok |
| HW-7-10 | SET_ANGLE 60 status | 0 | 0 | ok |
