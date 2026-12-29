# Stage 5: UART and interrupts - validation status

> Status at the end of stage 5. TC-020..024 have since been run; see the
> [final validation report](final_validation_report.md).

Board: NUCLEO-F446RE, USART2 on PA2 (TX) / PA3 (RX) through the ST-LINK virtual COM port, 115200 8N1, HSI 16 MHz.

## What was built

| Area | Files |
|---|---|
| USART2 driver (register level, BRR computed from clock and baud rate, polling TX/RX, RX interrupt, error counters) | `firmware/drivers/uart.c`, `firmware/include/uart.h` |
| NVIC enable / disable (ISER/ICER, write-1-to-set / write-1-to-clear) | `firmware/drivers/nvic.c`, `firmware/include/nvic.h` |
| EXTI13 on PC13 (falling edge, `EXTI_PR` write-1-to-clear) | `firmware/drivers/exti.c`, `firmware/include/exti.h` |
| Vector table with USART2 (IRQ38) and EXTI15_10 (IRQ40) entries, weak default handlers | `firmware/startup/startup.c` |
| Button -> LED experiment (ISR in `main.c`) | `firmware/src/main.c` |

## Manual results (learning phase, console output, no logs kept in the repository)

These were run with throw-away demo scripts and earlier firmware variants. They are **not** reproducible
from the current repository state and carry no evidence files, so they are a record, not proof.

| Check | Result | Reproducible today |
|---|---|---|
| MCU -> PC byte transmission | PASS | no (current `main.c` does not transmit) |
| UART echo, one byte | PASS | no (needs echo firmware) |
| Echo of all 256 byte values | PASS | no (needs echo firmware) |
| Reception of `ABC` through the ISR | PASS | yes, TC-020 |
| EXTI13 button -> LED | PASS | no automated test (needs a physical button press) |
| Regression after adding error handling | PASS | partly (TC-011..019, TC-020) |
| Overrun fault injection (SR = 0x000000F8, ORE set, error count 1, flags 0x08, last byte 0x5A) | PASS | yes, TC-021..023 |
| Recovery after overrun | PASS | yes, TC-023 |
| Framing error by BREAK | **INCONCLUSIVE** | TC-024 |

Framing error: the injection could not be proven through the ST-LINK virtual COM port, so the firmware's
FE handling is **not** claimed as verified.

## Automated tests

| IDs | Runner | Status |
|---|---|---|
| TC-011..TC-019 USART2 register configuration | `tests/hardware/run_uart_tests.py` | PASS, run 20261222T094844Z (evidence in `evidence/uart/TC-011-019-usart2-config/`). The earlier run 20261222T094420Z is FAIL and is kept. |
| TC-020..TC-024 interrupt RX, overrun injection, recovery, BREAK | `tests/hardware/run_uart_irq_tests.py` | **NOT RUN** on hardware yet (board not attached when the runner was written). Check rules are unit-tested in `tests/unit/test_uart_irq_checks.py`. |

## Open items

- Run `run_uart_irq_tests.py` on the board and archive the evidence; then delete `tests/hardware/legacy_demos/`.
- Decide how to keep an echo / transmit test (needs a firmware echo mode; not added yet).
- Load test and continuous reception (several bytes back to back, ISR latency).
- Physical verification of the Framing error (for example a second adapter or the logic analyzer driving a break on PA3).
- Parity and noise errors are untested.
- Ring buffer integration: stage 6.
