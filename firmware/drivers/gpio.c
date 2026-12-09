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