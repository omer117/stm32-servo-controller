#ifndef STM32F446RE_H
#define STM32F446RE_H

#include <stdint.h>
#include <stddef.h>

// Peripheral base addresses
#define RCC_BASE       0x40023800UL
#define GPIOA_BASE     0x40020000UL
#define GPIOB_BASE     0x40020400UL
#define GPIOC_BASE     0x40020800UL

// RCC registers
#define RCC_AHB1ENR    (*(volatile uint32_t *)(RCC_BASE + 0x30UL))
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
_Static_assert(offsetof(GPIO_TypeDef, MODER)   == 0x00, "MODER offset");
_Static_assert(offsetof(GPIO_TypeDef, OTYPER)  == 0x04, "OTYPER offset");
_Static_assert(offsetof(GPIO_TypeDef, OSPEEDR) == 0x08, "OSPEEDR offset");
_Static_assert(offsetof(GPIO_TypeDef, PUPDR)   == 0x0C, "PUPDR offset");
_Static_assert(offsetof(GPIO_TypeDef, IDR)     == 0x10, "IDR offset");
_Static_assert(offsetof(GPIO_TypeDef, ODR)     == 0x14, "ODR offset");
_Static_assert(offsetof(GPIO_TypeDef, BSRR)    == 0x18, "BSRR offset");
_Static_assert(offsetof(GPIO_TypeDef, LCKR)    == 0x1C, "LCKR offset");
_Static_assert(offsetof(GPIO_TypeDef, AFRL)    == 0x20, "AFRL offset");
_Static_assert(offsetof(GPIO_TypeDef, AFRH)    == 0x24, "AFRH offset");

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
_Static_assert(offsetof(TIM_TypeDef, CR1)   == 0x00, "CR1 offset");
_Static_assert(offsetof(TIM_TypeDef, EGR)   == 0x14, "EGR offset");
_Static_assert(offsetof(TIM_TypeDef, CCMR1) == 0x18, "CCMR1 offset");
_Static_assert(offsetof(TIM_TypeDef, CCER)  == 0x20, "CCER offset");
_Static_assert(offsetof(TIM_TypeDef, CNT)   == 0x24, "CNT offset");
_Static_assert(offsetof(TIM_TypeDef, PSC)   == 0x28, "PSC offset");
_Static_assert(offsetof(TIM_TypeDef, ARR)   == 0x2C, "ARR offset");
_Static_assert(offsetof(TIM_TypeDef, CCR1)  == 0x34, "CCR1 offset");

// TIM3 peripheral instance
#define TIM3 ((TIM_TypeDef *)TIM3_BASE)

#endif