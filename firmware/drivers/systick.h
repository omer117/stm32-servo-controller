#ifndef SYSTICK_H
#define SYSTICK_H

#include "device/stm32f446re.h"

#include <stdbool.h>
#include <stdint.h>

/*
 * 1 ms time base from the Cortex-M4 SysTick timer, clocked by the processor.
 *
 *   reload = core_clock_hz / 1000 - 1 = 16000000 / 1000 - 1 = 15999
 *
 * The timer counts reload..0, so one period is reload + 1 = 16000 clocks = 1 ms.
 * Accuracy is that of the clock source (HSI).
 */

#define SYSTICK_CSR_ENABLE    (1U << 0U) /* start the counter */
#define SYSTICK_CSR_TICKINT   (1U << 1U) /* exception 15 on reaching 0 */
#define SYSTICK_CSR_CLKSOURCE (1U << 2U) /* 1: processor clock, 0: AHB / 8 */

#define SYSTICK_TICK_HZ 1000U

/*
 * Configure and start the timer. Returns false, touching nothing, if the clock
 * is too slow for a reload value of at least 1.
 */
bool systick_configure(SysTick_TypeDef *regs, uint32_t core_clock_hz);

/* systick_configure() on the real SysTick. */
bool systick_init(uint32_t core_clock_hz);

/*
 * Milliseconds since start. Wraps after about 49.7 days: compare times only by
 * unsigned subtraction, (uint32_t)(now - then). Callable from any context.
 */
uint32_t systick_millis(void);

void SysTick_Handler(void);

#endif /* SYSTICK_H */
