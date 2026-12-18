#ifndef TIMER_H
#define TIMER_H

#include "stm32f446re.h"

void timer_pwm_init(TIM_TypeDef *timer, uint16_t prescaler, uint16_t period, uint16_t pulse);

void timer_pwm_set_pulse(TIM_TypeDef *timer, uint16_t pulse);

void timer_start(TIM_TypeDef *timer);
void timer_stop(TIM_TypeDef *timer);

#endif