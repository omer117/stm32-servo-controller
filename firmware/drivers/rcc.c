#include "rcc.h"
#include "stm32f446re.h"

void rcc_enable_gpioa(void) {
    RCC_AHB1ENR |= (1U << 0);
    (void)RCC_AHB1ENR;
}

void rcc_enable_usart2(void) {
    RCC_APB1ENR |= (1U << 17);
    (void)RCC_APB1ENR;
}

void rcc_enable_gpiob(void) {
    RCC_AHB1ENR |= (1U << 1);
    (void)RCC_AHB1ENR;
}

void rcc_enable_gpioc(void) {
    RCC_AHB1ENR |= (1U << 2);
    (void)RCC_AHB1ENR;
}

void rcc_enable_tim3(void) {
    RCC_APB1ENR |= (1U << 1);
    (void)RCC_APB1ENR;
}

void rcc_enable_syscfg(void) {
    RCC_APB2ENR |= (1U << 14U);
    (void)RCC_APB2ENR;
}
