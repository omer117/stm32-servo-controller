# TC-020 to TC-024: USART2 interrupt reception and error handling (automated)

- Run (UTC): 20261229T150434Z
- Overall verdict: **INCONCLUSIVE**
- Device under test: STM32 NUCLEO-F446RE, USART2 on PA2 (TX) / PA3 (RX), 115200 8N1
- Serial port: COM3
- Source revision: `316666a` (dirty working tree)
- ELF: `build/firmware.elf` SHA-256 `53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678`
- Tools: GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3

| Test ID | Check | Verdict | Details |
|---|---|---|---|
| TC-020 | Interrupt-driven reception of 'ABC' | **PASS** | rx_count +3 (expected +3), last byte 0x43 (expected 0x43), errors +0 |
| TC-021 | Overrun fault injection (IRQ38 masked): ORE set in USART2_SR | **PASS** | USART2_SR = 0x000000F8, ORE (bit 3) = 1 |
| TC-022 | ISR detects and counts the overrun (error count +1, ORE flag recorded) | **PASS** | error count +1 (expected +1), error flags 0x08 |
| TC-023 | Reception recovers after the overrun ('Z' received, no new error) | **PASS** | rx_count +1 (expected +1), last byte 0x5A (expected 0x5A), errors +0 (expected +0) |
| TC-024 | Framing error via BREAK is detected and recovered from | **INCONCLUSIVE** | the firmware counters went backwards: the BREAK reset the target (the ST-LINK pulses NRST), so no framing error reached USART2 |

## Limitations

- Only the Overrun fault is injected in a proven way (IRQ38 masked through the debugger).
- PE and NF errors are not tested. FE is not tested either: the NUCLEO ST-LINK turns a serial BREAK into a target reset, so TC-024 cannot inject it through the virtual COM port.
- Four to five bytes per test: no load or continuous-reception test yet.
