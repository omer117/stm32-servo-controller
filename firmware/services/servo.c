#include "services/servo.h"
#include "drivers/timer.h"

// 16 MHz / (15 + 1) = 1 MHz, so one count is 1 us; (19999 + 1) us = 20 ms period.
#define SERVO_PWM_PRESCALER 15U
#define SERVO_PWM_PERIOD    19999U


static uint16_t servo_angle_to_pulse(uint8_t angle)
{
    if(angle>=180){
        return 2000;
    }
    return 1000+(50*angle/9);
}

void servo_pwm_init(TIM_TypeDef *timer, uint8_t initial_angle){
    timer_pwm_init(timer, SERVO_PWM_PRESCALER, SERVO_PWM_PERIOD,
                   servo_angle_to_pulse(initial_angle));
}

void servo_set_angle(uint8_t angle){
    uint16_t pulse = servo_angle_to_pulse(angle);
    timer_pwm_set_pulse(TIM3,pulse);

}