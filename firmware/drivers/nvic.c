#include "nvic.h"
#include "stm32f446re.h"

void nvic_enable_irq(uint8_t irq_number) {
    uint32_t register_index = irq_number / 32U;
    uint32_t bit_index = irq_number % 32U;

    // notice here, that this register family (those who control the interrupt segment) act in a
    // "W1S" way, you cannot write 0's into it, only 1.
    NVIC_ISER[register_index] = (1U << bit_index);
}

// this function lets us to disable the 1's on the interrupt segments, it does the opposite of
// "nvic_enable_irq" function
void nvic_disable_irq(uint8_t irq_number) {
    uint32_t register_index = irq_number / 32U;
    uint32_t bit_index = irq_number % 32U;

    NVIC_ICER[register_index] = (1U << bit_index);
}