#include "exti.h"
#include "stm32f446re.h"

#define EXTI_LINE       (1U << 13U)
#define EXTI_PORT_MASK  (0xFU << 4U)
#define EXTI_PORT_C     (2U << 4U)

void exti_init_pc13(void)
{
    // Mask interrupt during configuration
    EXTI_IMR &= ~EXTI_LINE;

    // Connect PC13 to EXTI13
    SYSCFG_EXTICR4 &= ~EXTI_PORT_MASK;
    SYSCFG_EXTICR4 |= EXTI_PORT_C;

    // Configure falling edge detection
    EXTI_RTSR &= ~EXTI_LINE;
    EXTI_FTSR |= EXTI_LINE;

    // Clear any pending interrupt flag (W1C)
    EXTI_PR = EXTI_LINE;

    // Unmask EXTI13
    EXTI_IMR |= EXTI_LINE;
}
