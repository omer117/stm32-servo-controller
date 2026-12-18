#include "timer.h"

void timer_pwm_init(TIM_TypeDef *timer,
                    uint16_t prescaler,
                    uint16_t period,
                    uint16_t pulse)
{
    if (timer == NULL || period == 0U ||
        (uint32_t)pulse > (uint32_t)period + 1U) {
        return;
    }

    // Stop counter and select up-counting
    timer->CR1 = 0U;

    // Disable channel 1 during configuration
    timer->CCER &= ~(1U << 0);

    // Configure timing registers
    timer->PSC  = prescaler;
    timer->ARR  = period;
    timer->CCR1 = pulse;

    // Enable ARR preload
    timer->CR1 |= (1U << 7);

    // Configure channel 1 as PWM mode 1
    timer->CCMR1 &= ~0xFFU;
    timer->CCMR1 |= (6U << 4);

    // Enable CCR1 preload
    timer->CCMR1 |= (1U << 3);

    // Select active-high polarity
    timer->CCER &= ~(1U << 1);

    // Load initial register values
    timer->EGR = (1U << 0);

    // Clear status flags
    timer->SR = 0U;

    // Enable channel 1 output
    timer->CCER |= (1U << 0);
}

void timer_pwm_set_pulse(TIM_TypeDef *timer,
                         uint16_t pulse)
{
    if (timer == NULL) {
        return;
    }

    if ((uint32_t)pulse > timer->ARR + 1U) {
        return;
    }

    timer->CCR1 = pulse;
}

void timer_start(TIM_TypeDef *timer)
{
    if (timer != NULL) {
        timer->CR1 |= (1U << 0);
    }
}

void timer_stop(TIM_TypeDef *timer)
{
    if (timer != NULL) {
        timer->CR1 &= ~(1U << 0);
    }
}