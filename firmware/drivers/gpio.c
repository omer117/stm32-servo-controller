#include "gpio.h"

void gpio_set_mode(GPIO_TypeDef *port, uint8_t pin, GPIO_Mode mode)
{
    if (port == NULL || pin > 15U || (uint32_t)mode > 3U) {
        return;
    }

    uint32_t shift = 2U * pin;

    port->MODER &= ~(3U << shift);
    port->MODER |= ((uint32_t)mode << shift);
}

void gpio_set_pin(GPIO_TypeDef *port, uint8_t pin)
{
    if (port == NULL || pin > 15U) {
        return;
    }

    port->BSRR = (1U << pin);
}

void gpio_reset_pin(GPIO_TypeDef *port, uint8_t pin)
{
    if (port == NULL || pin > 15U) {
        return;
    }

    port->BSRR = (1U << (pin + 16U));
}

void gpio_set_alternate_function(GPIO_TypeDef *port,
                                 uint8_t pin,
                                 uint8_t af)
{
    if (port == NULL || pin > 15U || af > 15U) {
        return;
    }

    uint32_t shift = 4U * (pin % 8U);

    if (pin < 8U) {
        port->AFRL &= ~(0xFU << shift);
        port->AFRL |= ((uint32_t)af << shift);
    } else {
        port->AFRH &= ~(0xFU << shift);
        port->AFRH |= ((uint32_t)af << shift);
    }
}