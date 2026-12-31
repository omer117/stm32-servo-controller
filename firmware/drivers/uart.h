#ifndef UART_H
#define UART_H

#include "lib/ring_buffer.h"
#include "device/stm32f446re.h"

#include <stddef.h>
#include <stdint.h>

void uart_init(USART_TypeDef *usart, uint32_t peripheral_clock, uint32_t baud_rate);
void uart_send_byte(USART_TypeDef *usart, uint8_t data);
uint8_t uart_receive_byte(USART_TypeDef *usart);
void uart_enable_rx_interrupt(USART_TypeDef *usart);
void USART2_IRQHandler(void);

/* Blocking: returns after the last byte is written to DR. No timeout. */
void uart_write(USART_TypeDef *usart, const uint8_t *data, size_t length);

/*
 * Destination of received bytes. Call with an initialized buffer before the RX
 * interrupt is enabled. NULL discards received bytes.
 */
void uart_rx_attach(RingBuffer *rx);

/* Body of USART2_IRQHandler, with the register block as a parameter. */
void uart_rx_handle(USART_TypeDef *usart);

/* Interrupts that reported PE, FE, NF or ORE since reset. Wraps. */
uint32_t uart_get_error_count(void);

#endif