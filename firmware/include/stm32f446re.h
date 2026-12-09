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

#endif