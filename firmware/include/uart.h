#ifndef UART_H
#define UART_H

#include "stm32f446re.h"

void uart_init(USART_TypeDef *usart, uint32_t peripheral_clock, uint32_t baud_rate);
void uart_send_byte(USART_TypeDef *usart, uint8_t data);
uint8_t uart_receive_byte(USART_TypeDef *usart);
void uart_enable_rx_interrupt(USART_TypeDef *usart);
void USART2_IRQHandler(void);

#endif