#include "gpio.h"
#include "rcc.h"

#define LED_PIN 5U

static void delay(volatile uint32_t count)
{
    while (count > 0U) {
        count--;
    }
}

int main(void)
{
    rcc_enable_gpioa();

    gpio_set_mode(GPIOA, LED_PIN, GPIO_MODE_OUTPUT);

    while (1) {
        gpio_set_pin(GPIOA, LED_PIN);
        delay(500000U);

        gpio_reset_pin(GPIOA, LED_PIN);
        delay(500000U);
    }
}