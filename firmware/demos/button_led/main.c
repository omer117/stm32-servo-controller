// Button -> LED external-interrupt demo (stage 5, board check HW-7-07 on 29.12).
//
// Not part of the servo firmware. Build it on its own with `make demo-button-led`
// and flash build/demo-button-led/demo-button-led.elf. Pressing the blue button B1
// (PC13) raises EXTI13; the EXTI15_10 handler lights the green LED LD2 (PA5).
#include "demos/button_led/exti.h"
#include "drivers/gpio.h"
#include "drivers/nvic.h"
#include "drivers/rcc.h"

#define LED_PIN 5U
#define BUTTON_PIN 13U

int main(void) {
    // Enable peripheral clocks
    rcc_enable_gpioa();
    rcc_enable_gpioc();
    rcc_enable_syscfg();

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
