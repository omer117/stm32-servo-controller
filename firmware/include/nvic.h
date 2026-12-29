#ifndef NVIC_H
#define NVIC_H

#include <stdint.h>

void nvic_enable_irq(uint8_t irq_number);
void nvic_disable_irq(uint8_t irq_number);

#endif
