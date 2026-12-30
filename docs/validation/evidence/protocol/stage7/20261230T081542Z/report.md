# Stage 7 protocol tests

- Run (UTC): 20261230T081542Z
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
| TC-PROTO-015 | 083 | analyzer | **PASS** | SET_LIMITS does not move the servo |  |

## Checks

| Test ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| TC-PROTO-015 | SET_ANGLE status | 0 | 0 | ok |
| TC-PROTO-015 | pulse before SET_LIMITS | 1500 +/- 23.1 us | 1501.8 us | ok |
| TC-PROTO-015 | SET_LIMITS status | 0 | 0 | ok |
| TC-PROTO-015 | pulse after SET_LIMITS | 1500 +/- 23.1 us | 1502.2 us | ok |
