# TC-011 to TC-019: USART2 configuration (automated)

- Run (UTC): 20261222T094420Z
- Overall verdict: **FAIL**
- Device under test: STM32 NUCLEO-F446RE, USART2 on PA2 (TX) / PA3 (RX)
- Source revision: `2574c2c` (dirty working tree)
- ELF: `build/firmware.elf` SHA-256 `8ff1c8fc5de92581eaefdb46217b66586d303d7ad63b6a86fcc05272b3a495d8`
- Tools: GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3

| Test ID | Check | Address | Mask | Expected | Actual (masked) | Raw | Verdict |
|---|---|---|---|---|---|---|---|
| TC-011 | USART2 clock enabled (RCC_APB1ENR bit 17) | 0x40023840 | 0x00020000 | 0x00020000 | 0x00000000 | 0x00000082 | **FAIL** |
| TC-012 | PA2 mode = alternate function | 0x40020000 | 0x00000030 | 0x00000020 | 0x00000020 | 0xA80020A0 | **PASS** |
| TC-013 | PA2 alternate function = AF7 | 0x40020020 | 0x00000F00 | 0x00000700 | 0x00000700 | 0x02007700 | **PASS** |
| TC-014 | PA3 mode = alternate function | 0x40020000 | 0x000000C0 | 0x00000080 | 0x00000080 | 0xA80020A0 | **PASS** |
| TC-015 | PA3 alternate function = AF7 | 0x40020020 | 0x0000F000 | 0x00007000 | 0x00007000 | 0x02007700 | **PASS** |
| TC-016 | USART2_BRR (115200 baud at 16 MHz) | 0x40004408 | 0xFFFFFFFF | 0x0000008B | 0x00000000 | 0x00000000 | **FAIL** |
| TC-017 | USART2_CR1 (8 data bits, no parity, TX+RX on) | 0x4000440C | 0xFFFFFFFF | 0x0000200C | 0x00000000 | 0x00000000 | **FAIL** |
| TC-018 | USART2_CR2 (1 stop bit) | 0x40004410 | 0xFFFFFFFF | 0x00000000 | 0x00000000 | 0x00000000 | **PASS** |
| TC-019 | USART2_CR3 (no DMA, no flow control) | 0x40004414 | 0xFFFFFFFF | 0x00000000 | 0x00000000 | 0x00000000 | **PASS** |

## Notes

- USART2 has no clock, so its registers ignore writes and read as 0. A PASS on a register that expects 0 is meaningless in this run.

## Limitations

- Configuration only: no byte was transmitted or received.
- The real baud rate was not measured (BRR assumes the clock really is 16 MHz).
- CR2 and CR3 expect their reset value (0), so a PASS does not prove they were written.
- Registers are read once, right after uart_init(); later changes are not detected.
