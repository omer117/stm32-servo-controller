#include "drivers/critical.h"

// Target only (Cortex-M instructions). "memory" keeps the compiler from moving
// accesses into or out of the masked region.

uint32_t critical_enter(void) {
    uint32_t primask;

    __asm volatile("mrs %0, primask" : "=r"(primask));
    __asm volatile("cpsid i" ::: "memory");
    return primask;
}

void critical_exit(uint32_t primask) { __asm volatile("msr primask, %0" ::"r"(primask) : "memory"); }
