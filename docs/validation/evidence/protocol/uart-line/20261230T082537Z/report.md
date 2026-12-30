# Stage 7 protocol tests

- Run (UTC): 20261230T082537Z
- Target: board, serial COM3
- git_rev: 1b5a952
- git_dirty: True
- elf: build/firmware.elf
- elf_sha256: 53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678
- tools: GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3
- analyzer: FX2 / fx2lafw, D0 = PA6, D1 = PA2, D2 = PA3
- host: Windows-11-10.0.26300-SP0
- image_check: flash identical to ELF (gdb compare-sections)

| Test ID | Requirements | Equipment | Verdict | Title | Reason |
|---|---|---|---|---|---|
| HW-7-11 | 001, 010..013, 020..022, 030..033 | analyzer | **PASS** | Every command decoded on both UART lines |  |
| HW-7-12 | 040 | analyzer | **PASS** | End angles commanded over UART |  |
| HW-7-13 | 072, 105 | analyzer | **PASS** | Framing error counted and recovered from |  |
| HW-7-14 | 002, 003, 041 | nucleo | **PASS** | 60 s of mixed traffic |  |

## Checks

| Test ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| HW-7-11 | SET_LIMITS 0..180 status | 0 | 0 | ok |
| HW-7-11 | PING status | 0 | 0 | ok |
| HW-7-11 | SET_ANGLE 90 status | 0 | 0 | ok |
| HW-7-11 | GET_ANGLE status | 0 | 0 | ok |
| HW-7-11 | GET_STATUS status | 0 | 0 | ok |
| HW-7-11 | SET_ANGLE 181 status | 3 | 3 | ok |
| HW-7-11 | SET_LIMITS 100..120 status | 4 | 4 | ok |
| HW-7-11 | unknown 0x10 status | 1 | 1 | ok |
| HW-7-11 | PING with 1 byte status | 2 | 2 | ok |
| HW-7-11 | bytes on PA3 (requests) | aa 55 02 05 00 b4 07 65 aa 55 00 03 6c 2d aa 55 01 01 5a 22 33 aa 55 00 02 4d 3d aa 55 00 04 8b 5d aa 55 01 01 b5 e3 3f aa 55 02 05 64 78 29 ba aa 55 00 10 3e 0f aa 55 01 03 00 ff ae | aa 55 02 05 00 b4 07 65 aa 55 00 03 6c 2d aa 55 01 01 5a 22 33 aa 55 00 02 4d 3d aa 55 00 04 8b 5d aa 55 01 01 b5 e3 3f aa 55 02 05 64 78 29 ba aa 55 00 10 3e 0f aa 55 01 03 00 ff ae | ok |
| HW-7-11 | bytes on PA2 (responses) | aa 55 01 85 00 c1 1f aa 55 01 83 00 67 b5 aa 55 01 81 00 05 d3 aa 55 02 82 00 5a 2d c7 aa 55 0b 84 00 00 b4 00 00 00 00 00 00 00 00 d9 9c aa 55 01 81 03 66 e3 aa 55 01 85 04 45 5f aa 55 01 90 01 66 f3 aa 55 01 83 02 25 95 | aa 55 01 85 00 c1 1f aa 55 01 83 00 67 b5 aa 55 01 81 00 05 d3 aa 55 02 82 00 5a 2d c7 aa 55 0b 84 00 00 b4 00 00 00 00 00 00 00 00 d9 9c aa 55 01 81 03 66 e3 aa 55 01 85 04 45 5f aa 55 01 90 01 66 f3 aa 55 01 83 02 25 95 | ok |
| HW-7-12 | SET_ANGLE 0 status | 0 | 0 | ok |
| HW-7-12 | GET_ANGLE after 0 | 0 | 0 | ok |
| HW-7-12 | pulse at 0 | 1000 +/- 17.1 us | 1002.1 us | ok |
| HW-7-12 | SET_ANGLE 180 status | 0 | 0 | ok |
| HW-7-12 | GET_ANGLE after 180 | 180 | 180 | ok |
| HW-7-12 | pulse at 180 | 2000 +/- 32.2 us | 2004.1 us | ok |
| HW-7-12 | SET_ANGLE 135 status | 0 | 0 | ok |
| HW-7-12 | GET_ANGLE after 135 | 135 | 135 | ok |
| HW-7-12 | pulse at 135 | 1750 +/- 28.4 us | 1753.8 us | ok |
| HW-7-13 | SET_LIMITS 45..150 | 0 | 0 | ok |
| HW-7-13 | 1: low level on PA3 | > 87 us | 157.0 us | ok |
| HW-7-13 | 1: next PING | 0 | 0 | ok |
| HW-7-13 | 1: UART error count increase | 1 | 1 | ok |
| HW-7-13 | 1: dropped bytes | 0 | 0 | ok |
| HW-7-13 | 1: limits kept, so no reset | (45, 150) | (45, 150) | ok |
| HW-7-13 | 1: angle | 135 | 135 | ok |
| HW-7-13 | 2: low level on PA3 | > 87 us | 156.0 us | ok |
| HW-7-13 | 2: next PING | 0 | 0 | ok |
| HW-7-13 | 2: UART error count increase | 1 | 1 | ok |
| HW-7-13 | 2: dropped bytes | 0 | 0 | ok |
| HW-7-13 | 2: limits kept, so no reset | (45, 150) | (45, 150) | ok |
| HW-7-13 | 2: angle | 135 | 135 | ok |
| HW-7-13 | 3: low level on PA3 | > 87 us | 157.0 us | ok |
| HW-7-13 | 3: next PING | 0 | 0 | ok |
| HW-7-13 | 3: UART error count increase | 1 | 1 | ok |
| HW-7-13 | 3: dropped bytes | 0 | 0 | ok |
| HW-7-13 | 3: limits kept, so no reset | (45, 150) | (45, 150) | ok |
| HW-7-13 | 3: angle | 135 | 135 | ok |
| HW-7-13 | last error flags in the ISR (FE = 0x02) | 2 | 2 | ok |
| HW-7-14 | requests | > 1000 | 17851 in 60 s, 4642 of them invalid on purpose | ok |
| HW-7-14 | failures | [] | [] | ok |
| HW-7-14 | worst latency | < 200 ms | 7.6 ms | ok |
| HW-7-14 | counters | (0, 0) | (0, 0) | ok |
| HW-7-14 | SET_ANGLE 135 at the end | 0 | 0 | ok |
