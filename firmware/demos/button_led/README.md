# Button -> LED demo

The stage 5 external-interrupt experiment, kept as a stand-alone program. It is not linked into the servo firmware.

Pressing the blue button B1 (PC13, falling edge) raises EXTI13. `EXTI15_10_IRQHandler` clears the pending bit (write-1-to-clear) and lights the green LED LD2 (PA5).

| File | What it does |
|---|---|
| `main.c` | Clocks for GPIOA, GPIOC and SYSCFG; PA5 output, PC13 input; IRQ40 enabled in the NVIC; the handler |
| `exti.c`, `exti.h` | EXTI13 routed to port C, falling edge, pending flag cleared, line unmasked |

It reuses the start-up code and the RCC, GPIO and NVIC drivers.

```sh
make demo-button-led
openocd -f board/st_nucleo_f4.cfg -c "program build/demo-button-led/demo-button-led.elf verify reset exit"
```

Board check: press B1 and LD2 lights (HW-7-07, passed by operator observation on 29.12.2026 when this code was still part of `main.c`; see [phase A results](../../../docs/validation/stage7_phase_a_results.md)). The stand-alone build has not been run on the board yet.
