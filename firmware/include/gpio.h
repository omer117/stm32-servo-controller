#ifndef GPIO_H
#define GPIO_H

#include "stm32f446re.h"

typedef enum {
    GPIO_MODE_INPUT     = 0U,
    GPIO_MODE_OUTPUT    = 1U,
    GPIO_MODE_ALTERNATE = 2U,
    GPIO_MODE_ANALOG    = 3U
} GPIO_Mode;

void gpio_set_mode(GPIO_TypeDef *port, uint8_t pin, GPIO_Mode mode);
void gpio_set_pin(GPIO_TypeDef *port, uint8_t pin);
void gpio_reset_pin(GPIO_TypeDef *port, uint8_t pin);
void gpio_set_alternate_function(GPIO_TypeDef *port,uint8_t pin,uint8_t af);
#endif