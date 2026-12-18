#include "gpio.h"
#include "rcc.h"
#include "timer.h"
#include "servo.h"



#define PWM_PIN        6U
#define PWM_AF         2U

#define PWM_PSC        15U
#define PWM_ARR        19999U
#define PWM_CCR        1250U

int main(void)
{
    // Enable peripheral clocks
    rcc_enable_gpioa();
    rcc_enable_tim3();

    // Connect PA6 to TIM3_CH1
    gpio_set_alternate_function(GPIOA, PWM_PIN, PWM_AF);
    gpio_set_mode(GPIOA, PWM_PIN, GPIO_MODE_ALTERNATE);

    // Configure PWM
    timer_pwm_init(TIM3, PWM_PSC, PWM_ARR, PWM_CCR);

    // Start hardware timer
    timer_start(TIM3);

    // set servo angle to 135
    servo_set_angle(135);

    // CPU idle
    while (1) {
    }
}