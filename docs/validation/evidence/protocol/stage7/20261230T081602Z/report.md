# Stage 7 protocol tests

- Run (UTC): 20261230T081602Z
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
| HW-7-10 | 041, 081, 082, 090, 093, 094 | analyzer | **PASS** | Limits and rejected requests leave the PWM unchanged |  |

## Checks

| Test ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| HW-7-10 | SET_ANGLE 90 | 0 | 0 | ok |
| HW-7-10 | SET_LIMITS 60..120 | 0 | 0 | ok |
| HW-7-10 | SET_ANGLE 60 status | 0 | 0 | ok |
| HW-7-10 | pulse at limit 60 | 1333 +/- 20.6 us | 1335.1 us | ok |
| HW-7-10 | SET_ANGLE 120 status | 0 | 0 | ok |
| HW-7-10 | pulse at limit 120 | 1666 +/- 25.7 us | 1668.8 us | ok |
| HW-7-10 | SET_ANGLE 59 status | 3 | 3 | ok |
| HW-7-10 | SET_ANGLE 121 status | 3 | 3 | ok |
| HW-7-10 | SET_ANGLE 200 status | 3 | 3 | ok |
| HW-7-10 | SET_LIMITS 130..150 status | 4 | 4 | ok |
| HW-7-10 | SET_ANGLE with 2 bytes status | 2 | 2 | ok |
| HW-7-10 | corrupted SET_ANGLE times out | True | True | ok |
| HW-7-10 | pulse after all rejections | 1666 +/- 25.7 us | 1669.4 us | ok |
