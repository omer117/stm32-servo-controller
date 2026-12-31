#include "app/app.h"
#include "drivers/critical.h"
#include "drivers/exti.h"
#include "drivers/gpio.h"
#include "drivers/nvic.h"
#include "drivers/rcc.h"
#include "drivers/systick.h"
#include "drivers/timer.h"
#include "drivers/uart.h"
#include "protocol/dispatcher.h"
#include "services/servo.h"

#define CORE_CLOCK 16000000U // HSI, no prescalers
#define UART_CLOCK 16000000U
#define UART_BAUD_RATE 115200U

#define PWM_PIN 6U
#define PWM_AF 2U

#define UART_TX_PIN 2U
#define UART_RX_PIN 3U
#define UART_AF 7U

#define LED_PIN 5U
#define BUTTON_PIN 13U

// Written by the USART2 ISR (rx) and the main loop.
static AppContext app;

static void transmit_response(const uint8_t *data, size_t length) {
    uart_write(USART2, data, length);
}

static const AppDependencies app_dependencies = {
    servo_set_angle,   systick_millis, uart_get_error_count,
    transmit_response, critical_enter, critical_exit,
};

int main(void) {
    // Enable peripheral clocks
    rcc_enable_gpioa();
    rcc_enable_tim3();
    rcc_enable_usart2();
    rcc_enable_gpioc();
    rcc_enable_syscfg();

    // Configure PWM with the dispatcher's initial angle already loaded, then
    // connect PA6 to TIM3_CH1 and start. The stopped counter already drives the
    // output high, so these steps stay adjacent.
    servo_pwm_init(TIM3, DISPATCHER_INITIAL_ANGLE);
    gpio_set_alternate_function(GPIOA, PWM_PIN, PWM_AF);
    gpio_set_mode(GPIOA, PWM_PIN, GPIO_MODE_ALTERNATE);
    timer_start(TIM3);

    // Time base and application state must exist before reception starts
    const bool ready = systick_init(CORE_CLOCK) && app_init(&app, &app_dependencies);

    // Route the serial link to the ST-LINK virtual COM port (the PC):
    //   PA2 = USART2_TX, MCU transmits responses to the PC
    //   PA3 = USART2_RX, MCU receives requests from the PC
    // Both pins use alternate function AF7 (USART1..3 on the F446RE).
    gpio_set_alternate_function(GPIOA, UART_TX_PIN, UART_AF);
    gpio_set_mode(GPIOA, UART_TX_PIN, GPIO_MODE_ALTERNATE);
    gpio_set_alternate_function(GPIOA, UART_RX_PIN, UART_AF);
    gpio_set_mode(GPIOA, UART_RX_PIN, GPIO_MODE_ALTERNATE);

    // Set USART connection and registers.
    uart_init(USART2, UART_CLOCK, UART_BAUD_RATE);

    if (ready) {
        uart_rx_attach(&app.rx);
        nvic_enable_irq(USART2_IRQ);
        uart_enable_rx_interrupt(USART2);
    }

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
        app_poll(&app);
    }
}

void EXTI15_10_IRQHandler(void) {
    if ((EXTI_PR & (1U << BUTTON_PIN)) != 0U) {
        // EXTI_PR is write-1-to-clear
        EXTI_PR = (1U << BUTTON_PIN);

        GPIOA->BSRR = (1U << LED_PIN);
    }
}
