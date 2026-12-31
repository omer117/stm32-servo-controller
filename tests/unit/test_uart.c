#include "drivers/systick.h"
#include "drivers/uart.h"
#include "unity.h"

#include <string.h>

/*
 * The real USART2 interrupt body against a register block in RAM. The RAM block
 * does not clear flags on read as the peripheral does; each test sets SR anew.
 */

#define SR_PE   (1U << 0U)
#define SR_FE   (1U << 1U)
#define SR_NF   (1U << 2U)
#define SR_ORE  (1U << 3U)
#define SR_RXNE (1U << 5U)
#define SR_TXE  (1U << 7U)

static USART_TypeDef usart;
static RingBuffer rx;

void setUp(void)
{
    memset(&usart, 0, sizeof usart);
    ring_buffer_init(&rx);
    uart_rx_attach(&rx);
}

void tearDown(void) {}

static void interrupt(uint32_t status, uint8_t data)
{
    usart.SR = status;
    usart.DR = data;
    uart_rx_handle(&usart);
}

static void test_byte_is_queued_with_its_reception_time(void)
{
    uint8_t byte = 0U;
    uint32_t stamp = 0U;

    SysTick_Handler();
    const uint32_t first = systick_millis();
    interrupt(SR_RXNE, 0x11U);
    SysTick_Handler();
    SysTick_Handler();
    interrupt(SR_RXNE, 0x22U);
    SysTick_Handler(); /* time passes before the consumer looks */

    TEST_ASSERT_TRUE(ring_buffer_pop(&rx, &byte, &stamp));
    TEST_ASSERT_EQUAL_HEX8(0x11U, byte);
    TEST_ASSERT_EQUAL_UINT32(first, stamp);
    TEST_ASSERT_TRUE(ring_buffer_pop(&rx, &byte, &stamp));
    TEST_ASSERT_EQUAL_HEX8(0x22U, byte);
    TEST_ASSERT_EQUAL_UINT32(first + 2U, stamp);
}

static void test_bytes_with_errors_are_not_queued(void)
{
    const uint32_t flags[] = {SR_PE, SR_FE, SR_NF, SR_ORE};

    for (uint32_t i = 0U; i < 4U; i++) {
        const uint32_t before = uart_get_error_count();

        interrupt(SR_RXNE | flags[i], 0x55U);
        TEST_ASSERT_TRUE(ring_buffer_is_empty(&rx));
        TEST_ASSERT_EQUAL_UINT32(before + 1U, uart_get_error_count());

        interrupt(flags[i], 0x55U); /* error without RXNE */
        TEST_ASSERT_TRUE(ring_buffer_is_empty(&rx));
        TEST_ASSERT_EQUAL_UINT32(before + 2U, uart_get_error_count());
    }
}

/* TC-PROTO-024: several flags in one interrupt count once. */
static void test_several_flags_count_once(void)
{
    const uint32_t before = uart_get_error_count();

    interrupt(SR_RXNE | SR_PE | SR_FE | SR_NF | SR_ORE, 0x55U);

    TEST_ASSERT_EQUAL_UINT32(before + 1U, uart_get_error_count());
}

static void test_no_flags_does_nothing(void)
{
    const uint32_t before = uart_get_error_count();

    interrupt(SR_TXE, 0x55U);

    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rx));
    TEST_ASSERT_EQUAL_UINT32(before, uart_get_error_count());
}

static void test_full_buffer_counts_the_drop(void)
{
    for (uint32_t i = 0U; i < RING_BUFFER_SIZE + 1U; i++) {
        interrupt(SR_RXNE, (uint8_t)i);
    }
    TEST_ASSERT_EQUAL_UINT32(2U, ring_buffer_get_dropped(&rx));
}

static void test_detached_receiver_discards(void)
{
    uart_rx_attach(NULL);
    interrupt(SR_RXNE, 0x11U);
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rx));
}

static void test_write_sends_to_the_data_register(void)
{
    static const uint8_t data[] = {1U, 2U, 3U};

    usart.SR = SR_TXE;
    uart_write(&usart, data, sizeof data);

    TEST_ASSERT_EQUAL_UINT32(3U, usart.DR); /* last byte written */
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_byte_is_queued_with_its_reception_time);
    RUN_TEST(test_bytes_with_errors_are_not_queued);
    RUN_TEST(test_several_flags_count_once);
    RUN_TEST(test_no_flags_does_nothing);
    RUN_TEST(test_full_buffer_counts_the_drop);
    RUN_TEST(test_detached_receiver_discards);
    RUN_TEST(test_write_sends_to_the_data_register);
    return UNITY_END();
}
