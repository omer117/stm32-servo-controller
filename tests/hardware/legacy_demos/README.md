# Legacy UART demo scripts (stage 5)

Standalone scripts written while learning UART/interrupts. They are kept only until the
automated runner has passed on hardware; they are **not** part of the test suite.

| Script | Replaced by | Note |
|---|---|---|
| `uart_irq_demo.py` | `run_uart_irq_tests.py` TC-020 | |
| `uart_overrun_demo.py` | `run_uart_irq_tests.py` TC-021..023 | |
| `uart_fault_demo.py` | `run_uart_irq_tests.py` TC-024 | BREAK injection was INCONCLUSIVE |
| `uart_echo_demo.py` | nothing yet | needs an echo firmware; the current `main.c` does not echo |

They hard-code `COM3` and run from the project root (`python tests/hardware/legacy_demos/<script>`).
