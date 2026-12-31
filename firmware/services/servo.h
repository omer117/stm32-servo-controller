#ifndef SERVO_H
#define SERVO_H

#include "device/stm32f446re.h"

#include <stdint.h>

/*
 * Configure channel 1 of the timer for 50 Hz servo PWM, assuming a 16 MHz
 * timer clock, with the pulse for initial_angle already loaded, so that the
 * first pulse is the right one. The counter is not started.
 */
void servo_pwm_init(TIM_TypeDef *timer, uint8_t initial_angle);

/* Writes TIM3. */
void servo_set_angle(uint8_t angle);


#endif