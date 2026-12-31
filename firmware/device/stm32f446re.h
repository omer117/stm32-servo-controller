#ifndef STM32F446RE_H
#define STM32F446RE_H

#include <stddef.h>
#include <stdint.h>

// Peripheral base addresses
#define RCC_BASE 0x40023800UL
#define GPIOA_BASE 0x40020000UL
#define GPIOB_BASE 0x40020400UL
#define GPIOC_BASE 0x40020800UL

// RCC registers
#define RCC_AHB1ENR (*(volatile uint32_t *)(RCC_BASE + 0x30UL))
#define RCC_APB1ENR (*(volatile uint32_t *)(RCC_BASE + 0x40UL))

// GPIO register layout
typedef struct {
    volatile uint32_t MODER;
    volatile uint32_t OTYPER;
    volatile uint32_t OSPEEDR;
    volatile uint32_t PUPDR;
    volatile const uint32_t IDR;
    volatile uint32_t ODR;
    volatile uint32_t BSRR;
    volatile uint32_t LCKR;
    volatile uint32_t AFRL;
    volatile uint32_t AFRH;
} GPIO_TypeDef;

// Compile-time layout validation
_Static_assert(offsetof(GPIO_TypeDef, MODER) == 0x00, "MODER offset");
_Static_assert(offsetof(GPIO_TypeDef, OTYPER) == 0x04, "OTYPER offset");
_Static_assert(offsetof(GPIO_TypeDef, OSPEEDR) == 0x08, "OSPEEDR offset");
_Static_assert(offsetof(GPIO_TypeDef, PUPDR) == 0x0C, "PUPDR offset");
_Static_assert(offsetof(GPIO_TypeDef, IDR) == 0x10, "IDR offset");
_Static_assert(offsetof(GPIO_TypeDef, ODR) == 0x14, "ODR offset");
_Static_assert(offsetof(GPIO_TypeDef, BSRR) == 0x18, "BSRR offset");
_Static_assert(offsetof(GPIO_TypeDef, LCKR) == 0x1C, "LCKR offset");
_Static_assert(offsetof(GPIO_TypeDef, AFRL) == 0x20, "AFRL offset");
_Static_assert(offsetof(GPIO_TypeDef, AFRH) == 0x24, "AFRH offset");

// GPIO peripheral instances
#define GPIOA ((GPIO_TypeDef *)GPIOA_BASE)
#define GPIOB ((GPIO_TypeDef *)GPIOB_BASE)
#define GPIOC ((GPIO_TypeDef *)GPIOC_BASE)

// TIM3 base address
#define TIM3_BASE 0x40000400UL

// TIM3 register layout
typedef struct {
    volatile uint32_t CR1;
    volatile uint32_t CR2;
    volatile uint32_t SMCR;
    volatile uint32_t DIER;
    volatile uint32_t SR;
    volatile uint32_t EGR;
    volatile uint32_t CCMR1;
    volatile uint32_t CCMR2;
    volatile uint32_t CCER;
    volatile uint32_t CNT;
    volatile uint32_t PSC;
    volatile uint32_t ARR;
    uint32_t RESERVED0;
    volatile uint32_t CCR1;
    volatile uint32_t CCR2;
    volatile uint32_t CCR3;
    volatile uint32_t CCR4;
} TIM_TypeDef;

// Compile-time layout validation
_Static_assert(offsetof(TIM_TypeDef, CR1) == 0x00, "CR1 offset");
_Static_assert(offsetof(TIM_TypeDef, EGR) == 0x14, "EGR offset");
_Static_assert(offsetof(TIM_TypeDef, CCMR1) == 0x18, "CCMR1 offset");
_Static_assert(offsetof(TIM_TypeDef, CCER) == 0x20, "CCER offset");
_Static_assert(offsetof(TIM_TypeDef, CNT) == 0x24, "CNT offset");
_Static_assert(offsetof(TIM_TypeDef, PSC) == 0x28, "PSC offset");
_Static_assert(offsetof(TIM_TypeDef, ARR) == 0x2C, "ARR offset");
_Static_assert(offsetof(TIM_TypeDef, CCR1) == 0x34, "CCR1 offset");

// TIM3 peripheral instance
#define TIM3 ((TIM_TypeDef *)TIM3_BASE)

// USART2 peripheral instance
#define USART2_BASE 0x40004400UL

typedef struct {
    volatile uint32_t SR;   // 0x00
    volatile uint32_t DR;   // 0x04
    volatile uint32_t BRR;  // 0x08
    volatile uint32_t CR1;  // 0x0C
    volatile uint32_t CR2;  // 0x10
    volatile uint32_t CR3;  // 0x14
    volatile uint32_t GTPR; // 0x18
} USART_TypeDef;

#define USART2 ((USART_TypeDef *)USART2_BASE)

// NVIC register mapping
#define NVIC_ISER_BASE 0xE000E100UL
#define NVIC_ICER_BASE 0xE000E180UL

#define NVIC_ISER ((volatile uint32_t *)NVIC_ISER_BASE)
#define NVIC_ICER ((volatile uint32_t *)NVIC_ICER_BASE)

// SysTick (ARM Cortex-M4 core peripheral, PM0214 section 4.5)
#define SYSTICK_BASE 0xE000E010UL

typedef struct {
    volatile uint32_t CSR;         // 0x00 control and status (STK_CTRL)
    volatile uint32_t RVR;         // 0x04 reload value, 24 bits (STK_LOAD)
    volatile uint32_t CVR;         // 0x08 current value, any write clears it (STK_VAL)
    volatile const uint32_t CALIB; // 0x0C calibration
} SysTick_TypeDef;

_Static_assert(offsetof(SysTick_TypeDef, RVR) == 0x04, "RVR offset");
_Static_assert(offsetof(SysTick_TypeDef, CVR) == 0x08, "CVR offset");

#define SYSTICK ((SysTick_TypeDef *)SYSTICK_BASE)

#define USART2_IRQ 38U
#define EXTI15_10_IRQ 40U

// SYSCFG / EXTI register mapping
#define SYSCFG_BASE 0x40013800UL
#define EXTI_BASE 0x40013C00UL
#define RCC_APB2ENR (*(volatile uint32_t *)(RCC_BASE + 0x44UL))

#define SYSCFG_EXTICR4 (*(volatile uint32_t *)(SYSCFG_BASE + 0x14UL))

#define EXTI_IMR (*(volatile uint32_t *)(EXTI_BASE + 0x00UL))
#define EXTI_RTSR (*(volatile uint32_t *)(EXTI_BASE + 0x08UL))
#define EXTI_FTSR (*(volatile uint32_t *)(EXTI_BASE + 0x0CUL))
#define EXTI_PR (*(volatile uint32_t *)(EXTI_BASE + 0x14UL))

#endif
