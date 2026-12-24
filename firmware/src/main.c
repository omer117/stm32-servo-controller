#include "exti.h"
#include "gpio.h"
#include "nvic.h"
#include "rcc.h"
#include "servo.h"
#include "timer.h"
#include "uart.h"

#define UART_CLOCK 16000000U
#define UART_BAUD_RATE 115200U

#define PWM_PIN 6U
#define PWM_AF 2U

#define PWM_PSC 15U
#define PWM_ARR 19999U
#define PWM_CCR 1250U

#define UART_TX_PIN 2U
#define UART_RX_PIN 3U
#define UART_AF 7U

#define LED_PIN 5U
#define BUTTON_PIN 13U

int main(void) {
    // Enable peripheral clocks
    rcc_enable_gpioa();
    rcc_enable_tim3();
    rcc_enable_usart2();
    rcc_enable_gpioc();
    rcc_enable_syscfg();

    // Connect PA6 to TIM3_CH1
    gpio_set_alternate_function(GPIOA, PWM_PIN, PWM_AF);
    gpio_set_mode(GPIOA, PWM_PIN, GPIO_MODE_ALTERNATE);

    // Configure PWM
    timer_pwm_init(TIM3, PWM_PSC, PWM_ARR, PWM_CCR);

    // Start hardware timer
    timer_start(TIM3);

    // set servo angle to 135
    servo_set_angle(135);

    // Connect PA2 and PA3 to USART2
    gpio_set_alternate_function(GPIOA, UART_TX_PIN, UART_AF);
    gpio_set_mode(GPIOA, UART_TX_PIN, GPIO_MODE_ALTERNATE);
    gpio_set_alternate_function(GPIOA, UART_RX_PIN, UART_AF);
    gpio_set_mode(GPIOA, UART_RX_PIN, GPIO_MODE_ALTERNATE);

    // Set USART connection and registers.
    uart_init(USART2, UART_CLOCK, UART_BAUD_RATE);

    nvic_enable_irq(USART2_IRQ);

    uart_enable_rx_interrupt(USART2);

    // Configure LED and button
    gpio_set_mode(GPIOA, LED_PIN, GPIO_MODE_OUTPUT);
    gpio_set_mode(GPIOC, BUTTON_PIN, GPIO_MODE_INPUT);

    // Initially turn LED off
    GPIOA->BSRR = (1U << (LED_PIN + 16U));

    // Configure external interrupt
    exti_init_pc13();

    // Enable interrupt in NVIC
    nvic_enable_irq(EXTI15_10_IRQ);

    while (1) {
    }
}

void EXTI15_10_IRQHandler(void) {
    if ((EXTI_PR & (1U << BUTTON_PIN)) != 0U) {
        // EXTI_PR is write-1-to-clear
        EXTI_PR = (1U << BUTTON_PIN);

        GPIOA->BSRR = (1U << LED_PIN);
    }
}





bool ring_buffer_is_empty(const RingBuffer *rb)
{
    return rb->head == rb->tail
}

bool ring_buffer_is_full(const RingBuffer *rb)
{
    return (rb->tail)%((rb->head)+1);
}