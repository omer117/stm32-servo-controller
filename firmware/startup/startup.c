#include <stdint.h>

extern const uint8_t _sidata;
extern uint8_t _sdata;
extern uint8_t _edata;

extern uint8_t _sbss;
extern uint8_t _ebss;

extern uint32_t _estack;

extern int main(void);

void Reset_Handler(void) {

    const uint8_t *src = &_sidata;
    uint8_t *dst = &_sdata;
    while ((uintptr_t)dst < (uintptr_t)&_edata) {
        *dst = *src;
        src++;
        dst++;
    }

    uint8_t *bssPtr = &_sbss;
    while ((uintptr_t)bssPtr < (uintptr_t)&_ebss) {
        *bssPtr = 0;
        bssPtr++;
    }

    main();

    while (1) {
    }
}

void Default_Handler(void) {
    while (1) {
    }
}

#define WEAK_HANDLER(name) void name(void) __attribute__((weak, alias("Default_Handler")))

WEAK_HANDLER(USART2_IRQHandler);
WEAK_HANDLER(NMI_Handler);
WEAK_HANDLER(HardFault_Handler);
WEAK_HANDLER(MemManage_Handler);
WEAK_HANDLER(BusFault_Handler);
WEAK_HANDLER(UsageFault_Handler);
WEAK_HANDLER(SVC_Handler);
WEAK_HANDLER(DebugMon_Handler);
WEAK_HANDLER(PendSV_Handler);
WEAK_HANDLER(SysTick_Handler);
WEAK_HANDLER(EXTI15_10_IRQHandler);

__attribute__((section(".isr_vector"), used, aligned(512)))
const uintptr_t vector_table[113] = {[0] = (uintptr_t)&_estack,
                                     [1] = (uintptr_t)Reset_Handler,
                                     [2] = (uintptr_t)NMI_Handler,
                                     [3] = (uintptr_t)HardFault_Handler,
                                     [4] = (uintptr_t)MemManage_Handler,
                                     [5] = (uintptr_t)BusFault_Handler,
                                     [6] = (uintptr_t)UsageFault_Handler,
                                     [11] = (uintptr_t)SVC_Handler,
                                     [12] = (uintptr_t)DebugMon_Handler,
                                     [14] = (uintptr_t)PendSV_Handler,
                                     [15] = (uintptr_t)SysTick_Handler,
                                     [16 ... 53] = (uintptr_t)Default_Handler,

                                     [54] = (uintptr_t)USART2_IRQHandler,

                                     [55] = (uintptr_t)Default_Handler,

                                     [56] = (uintptr_t)EXTI15_10_IRQHandler,

                                     [57 ... 112] = (uintptr_t)Default_Handler,
};