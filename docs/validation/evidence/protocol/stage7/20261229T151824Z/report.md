# Stage 7 protocol tests

- Run (UTC): 20261229T151824Z
- Target: board, serial COM3
- git_rev: 2b431f1
- git_dirty: True
- elf: build/firmware.elf
- elf_sha256: 53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678
- tools: GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3
- analyzer: FX2 / fx2lafw, D0 = PA6
- host: Windows-11-10.0.26300-SP0
- image_check: flash identical to ELF (gdb compare-sections)

| Test ID | Requirements | Equipment | Verdict | Title | Reason |
|---|---|---|---|---|---|
| TC-PROTO-015 | 083 | analyzer | **PASS** | SET_LIMITS does not move the servo |  |
| TC-PROTO-017 | 040, 042 | analyzer | **PASS** | SET_ANGLE drives the PWM |  |
| TC-PROTO-042 | 110 | analyzer | **NOT RUN** | First PWM pulse after reset | the reset was not visible in the capture |
| HW-7-10 | 041, 081, 082, 090, 093, 094 | analyzer | **PASS** | Limits and rejected requests leave the PWM unchanged |  |

## Checks

| Test ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| TC-PROTO-015 | SET_ANGLE status | 0 | 0 | ok |
| TC-PROTO-015 | pulse before SET_LIMITS | 1500 +/- 23.1 us | 1502.9 us | ok |
| TC-PROTO-015 | SET_LIMITS status | 0 | 0 | ok |
| TC-PROTO-015 | pulse after SET_LIMITS | 1500 +/- 23.1 us | 1502.7 us | ok |
| TC-PROTO-017 | SET_ANGLE 45 status | 0 | 0 | ok |
| TC-PROTO-017 | pulse at 45 | 1250 +/- 19.4 us | 1252.4 us | ok |
| TC-PROTO-017 | SET_ANGLE 90 status | 0 | 0 | ok |
| TC-PROTO-017 | pulse at 90 | 1500 +/- 23.1 us | 1502.6 us | ok |
| TC-PROTO-017 | SET_ANGLE 135 status | 0 | 0 | ok |
| TC-PROTO-017 | pulse at 135 | 1750 +/- 26.9 us | 1752.8 us | ok |
| TC-PROTO-017 | SET_ANGLE 200 status | 3 | 3 | ok |
| TC-PROTO-017 | pulse after rejection | 1750 +/- 26.9 us | 1753.0 us | ok |
| HW-7-10 | SET_ANGLE 90 | 0 | 0 | ok |
| HW-7-10 | SET_LIMITS 60..120 | 0 | 0 | ok |
| HW-7-10 | SET_ANGLE 60 status | 0 | 0 | ok |
| HW-7-10 | pulse at limit 60 | 1333 +/- 20.6 us | 1334.9 us | ok |
| HW-7-10 | SET_ANGLE 120 status | 0 | 0 | ok |
| HW-7-10 | pulse at limit 120 | 1666 +/- 25.7 us | 1669.1 us | ok |
| HW-7-10 | SET_ANGLE 59 status | 3 | 3 | ok |
| HW-7-10 | SET_ANGLE 121 status | 3 | 3 | ok |
| HW-7-10 | SET_ANGLE 200 status | 3 | 3 | ok |
| HW-7-10 | SET_LIMITS 130..150 status | 4 | 4 | ok |
| HW-7-10 | SET_ANGLE with 2 bytes status | 2 | 2 | ok |
| HW-7-10 | corrupted SET_ANGLE times out | True | True | ok |
| HW-7-10 | pulse after all rejections | 1666 +/- 25.7 us | 1668.5 us | ok |
