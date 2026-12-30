# Stage 7 protocol tests

- Run (UTC): 20261230T081552Z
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
| TC-PROTO-017 | 040, 042 | analyzer | **PASS** | SET_ANGLE drives the PWM |  |

## Checks

| Test ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| TC-PROTO-017 | SET_ANGLE 45 status | 0 | 0 | ok |
| TC-PROTO-017 | pulse at 45 | 1250 +/- 19.4 us | 1252.4 us | ok |
| TC-PROTO-017 | SET_ANGLE 90 status | 0 | 0 | ok |
| TC-PROTO-017 | pulse at 90 | 1500 +/- 23.1 us | 1502.4 us | ok |
| TC-PROTO-017 | SET_ANGLE 135 status | 0 | 0 | ok |
| TC-PROTO-017 | pulse at 135 | 1750 +/- 26.9 us | 1753.0 us | ok |
| TC-PROTO-017 | SET_ANGLE 200 status | 3 | 3 | ok |
| TC-PROTO-017 | pulse after rejection | 1750 +/- 26.9 us | 1752.8 us | ok |
