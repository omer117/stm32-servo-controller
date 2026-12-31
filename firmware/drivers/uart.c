#include "drivers/uart.h"

#include "drivers/systick.h"

// USART_SR flags
#define USART_SR_PE (1U << 0U)
#define USART_SR_FE (1U << 1U)
#define USART_SR_NF (1U << 2U)
#define USART_SR_ORE (1U << 3U)
#define USART_SR_RXNE (1U << 5U)
#define USART_SR_TXE (1U << 7U)

// USART_CR1 bits
#define USART_CR1_RE (1U << 2U)
#define USART_CR1_TE (1U << 3U)
#define USART_CR1_RXNEIE (1U << 5U)
#define USART_CR1_UE (1U << 13U)

#define USART_SR_ERROR_MASK (USART_SR_PE | USART_SR_FE | USART_SR_NF | USART_SR_ORE)

static volatile uint32_t uart_error_count = 0U;
static volatile uint32_t uart_last_errors = 0U;
static volatile uint8_t uart_last_byte = 0U;
static volatile uint32_t uart_rx_count = 0U;
// Written before the RX interrupt is enabled, read by the ISR.
static RingBuffer *volatile uart_rx_buffer = NULL;

void uart_init(USART_TypeDef *usart, uint32_t peripheral_clock, uint32_t baud_rate) {
    // Reset configuration
    usart->CR1 = 0U;
    usart->CR2 = 0U;
    usart->CR3 = 0U;

    // Configure baud rate
    usart->BRR = (peripheral_clock + baud_rate / 2U) / baud_rate;

    // Enable transmitter and receiver
    usart->CR1 |= USART_CR1_TE | USART_CR1_RE;

    // Enable USART
    usart->CR1 |= USART_CR1_UE;
}

void uart_send_byte(USART_TypeDef *usart, uint8_t data) {
    while ((usart->SR & USART_SR_TXE) == 0U) {
    }
    usart->DR = data;
}

uint8_t uart_receive_byte(USART_TypeDef *usart) {
    while ((usart->SR & USART_SR_RXNE) == 0U) {
    }

    return (uint8_t)(usart->DR);
}

// Reading SR and then DR clears PE/FE/NF/ORE (not a write-1-to-clear register), so the
// error path must still read DR.
void USART2_IRQHandler(void) { uart_rx_handle(USART2); }

void uart_rx_handle(USART_TypeDef *usart) {
    uint32_t status = usart->SR;
    uint32_t errors = status & USART_SR_ERROR_MASK;

    if ((status & USART_SR_RXNE) != 0U || errors != 0U) {
        uint8_t data = (uint8_t)usart->DR;

        if (errors != 0U) {
            uart_error_count++;
            uart_last_errors = errors;

            return;
        }

        uart_last_byte = data;
        uart_rx_count++;

        RingBuffer *rx = uart_rx_buffer;
        if (rx != NULL) {
            // A full buffer counts the drop itself.
            (void)ring_buffer_push(rx, data, systick_millis());
        }
    }
}

void uart_enable_rx_interrupt(USART_TypeDef *usart) { usart->CR1 |= USART_CR1_RXNEIE; }

void uart_write(USART_TypeDef *usart, const uint8_t *data, size_t length) {
    for (size_t i = 0U; i < length; i++) {
        uart_send_byte(usart, data[i]);
    }
}

void uart_rx_attach(RingBuffer *rx) { uart_rx_buffer = rx; }

uint32_t uart_get_error_count(void) { return uart_error_count; }
