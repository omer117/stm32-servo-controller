#include "drivers/systick.h"

static volatile uint32_t milliseconds;

bool systick_configure(SysTick_TypeDef *regs, uint32_t core_clock_hz) {
    const uint32_t clocks_per_tick = core_clock_hz / SYSTICK_TICK_HZ;

    // A uint32_t clock gives at most 4294966, inside the 24-bit reload register.
    if (clocks_per_tick < 2U) {
        return false;
    }

    regs->CSR = 0U; // stop while configuring
    regs->RVR = clocks_per_tick - 1U;
    regs->CVR = 0U; // clears the count and COUNTFLAG
    regs->CSR = SYSTICK_CSR_CLKSOURCE | SYSTICK_CSR_TICKINT | SYSTICK_CSR_ENABLE;
    return true;
}

bool systick_init(uint32_t core_clock_hz) { return systick_configure(SYSTICK, core_clock_hz); }

// An aligned 32-bit load is a single access on Cortex-M4, so no masking is needed.
uint32_t systick_millis(void) { return milliseconds; }

void SysTick_Handler(void) { milliseconds++; }
