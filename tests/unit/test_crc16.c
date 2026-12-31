#include "lib/crc16.h"
#include "unity.h"
#include <string.h>

/*
 * Expected values come from Python's binascii.crc_hqx(data, 0xFFFF), an
 * implementation independent of firmware/lib/crc16.c.
 */

void setUp(void) {}
void tearDown(void) {}

static void test_empty_input_returns_initial_value(void)
{
    const uint8_t unused = 0xA5U;

    TEST_ASSERT_EQUAL_HEX16(0xFFFFU, crc16_ccitt(&unused, 0U));
    TEST_ASSERT_EQUAL_HEX16(0xFFFFU, crc16_ccitt(NULL, 0U));
}

static void test_ascii_1(void)
{
    TEST_ASSERT_EQUAL_HEX16(0xC782U, crc16_ccitt((const uint8_t *)"1", 1U));
}

static void test_ascii_123456789_check_value(void)
{
    TEST_ASSERT_EQUAL_HEX16(0x29B1U, crc16_ccitt((const uint8_t *)"123456789", 9U));
}

/* ----- Example frames, protocol specification section 7 ----- */

/* header(2) + length + command + CRC(2); length byte is the payload size. */
#define FRAME_OVERHEAD 6U

/* CRC covers Length, Command ID and Payload; it is stored low byte first. */
static void check_frame(const uint8_t *frame, size_t size)
{
    TEST_ASSERT_EQUAL_UINT8(0xAAU, frame[0]);
    TEST_ASSERT_EQUAL_UINT8(0x55U, frame[1]);
    TEST_ASSERT_EQUAL_size_t(frame[2] + FRAME_OVERHEAD, size);

    const uint16_t wire_crc =
        (uint16_t)((uint16_t)frame[size - 2U] | ((uint16_t)frame[size - 1U] << 8U));

    TEST_ASSERT_EQUAL_HEX16(wire_crc, crc16_ccitt(&frame[2], size - 4U));
}

#define FRAME_TEST(name, ...)                      \
    static void name(void)                         \
    {                                              \
        static const uint8_t frame[] = {__VA_ARGS__}; \
        check_frame(frame, sizeof frame);          \
    }

FRAME_TEST(test_frame_ping_request,
           0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D)
FRAME_TEST(test_frame_ping_response_ok,
           0xAA, 0x55, 0x01, 0x83, 0x00, 0x67, 0xB5)
FRAME_TEST(test_frame_set_angle_90_request,
           0xAA, 0x55, 0x01, 0x01, 0x5A, 0x22, 0x33)
FRAME_TEST(test_frame_set_angle_response_ok,
           0xAA, 0x55, 0x01, 0x81, 0x00, 0x05, 0xD3)
FRAME_TEST(test_frame_set_angle_200_request,
           0xAA, 0x55, 0x01, 0x01, 0xC8, 0xD9, 0x90)
FRAME_TEST(test_frame_set_angle_response_out_of_range,
           0xAA, 0x55, 0x01, 0x81, 0x03, 0x66, 0xE3)
FRAME_TEST(test_frame_get_angle_request,
           0xAA, 0x55, 0x00, 0x02, 0x4D, 0x3D)
FRAME_TEST(test_frame_get_angle_response_90,
           0xAA, 0x55, 0x02, 0x82, 0x00, 0x5A, 0x2D, 0xC7)
FRAME_TEST(test_frame_get_status_request,
           0xAA, 0x55, 0x00, 0x04, 0x8B, 0x5D)
FRAME_TEST(test_frame_get_status_response,
           0xAA, 0x55, 0x0B, 0x84, 0x00, 0x00, 0xB4, 0x05, 0x00, 0x00, 0x00,
           0x01, 0x00, 0x00, 0x00, 0xD3, 0xA2)
FRAME_TEST(test_frame_set_limits_30_150_request,
           0xAA, 0x55, 0x02, 0x05, 0x1E, 0x96, 0x5B, 0x41)
FRAME_TEST(test_frame_set_limits_response_ok,
           0xAA, 0x55, 0x01, 0x85, 0x00, 0xC1, 0x1F)
FRAME_TEST(test_frame_unknown_command_request,
           0xAA, 0x55, 0x00, 0x10, 0x3E, 0x0F)
FRAME_TEST(test_frame_unknown_command_response,
           0xAA, 0x55, 0x01, 0x90, 0x01, 0x66, 0xF3)

/* ----- Sensitivity ----- */

static void test_every_single_bit_flip_changes_crc(void)
{
    uint8_t data[] = "123456789";
    const size_t length = 9U;
    const uint16_t original = crc16_ccitt(data, length);

    for (size_t i = 0U; i < length; i++) {
        for (uint8_t bit = 0U; bit < 8U; bit++) {
            data[i] ^= (uint8_t)(1U << bit);
            TEST_ASSERT_NOT_EQUAL_HEX16(original, crc16_ccitt(data, length));
            data[i] ^= (uint8_t)(1U << bit);
        }
    }
}

static void test_byte_order_changes_crc(void)
{
    const uint8_t forward[] = {0x12U, 0x34U};
    const uint8_t swapped[] = {0x34U, 0x12U};

    TEST_ASSERT_EQUAL_HEX16(0x0EC9U, crc16_ccitt(forward, sizeof forward));
    TEST_ASSERT_EQUAL_HEX16(0xE62DU, crc16_ccitt(swapped, sizeof swapped));
}

/* ----- Binary input ----- */

static void test_binary_0x00_and_0xFF(void)
{
    const uint8_t zero[] = {0x00U};
    const uint8_t ones[] = {0xFFU};
    const uint8_t mixed[] = {0x00U, 0xFFU, 0x00U, 0xFFU};

    TEST_ASSERT_EQUAL_HEX16(0xE1F0U, crc16_ccitt(zero, sizeof zero));
    TEST_ASSERT_EQUAL_HEX16(0xFF00U, crc16_ccitt(ones, sizeof ones));
    TEST_ASSERT_EQUAL_HEX16(0x5553U, crc16_ccitt(mixed, sizeof mixed));
}

/* An embedded or leading 0x00 is data, not a terminator. */
static void test_long_runs_of_0x00_and_0xFF(void)
{
    uint8_t data[32];

    memset(data, 0x00, sizeof data);
    TEST_ASSERT_EQUAL_HEX16(0xF14CU, crc16_ccitt(data, sizeof data));

    memset(data, 0xFF, sizeof data);
    TEST_ASSERT_EQUAL_HEX16(0x75F8U, crc16_ccitt(data, sizeof data));
}

static void test_all_256_byte_values(void)
{
    uint8_t data[256];

    for (size_t i = 0U; i < sizeof data; i++) {
        data[i] = (uint8_t)i;
    }

    TEST_ASSERT_EQUAL_HEX16(0x3FBDU, crc16_ccitt(data, sizeof data));
}

/* ----- Incremental API ----- */

static uint16_t crc_by_bytes(const uint8_t *data, size_t length)
{
    uint16_t crc = CRC16_CCITT_INIT;

    for (size_t i = 0U; i < length; i++) {
        crc = crc16_update(crc, data[i]);
    }
    return crc;
}

static void test_incremental_empty_input_is_initial_value(void)
{
    TEST_ASSERT_EQUAL_HEX16(0xFFFFU, crc_by_bytes(NULL, 0U));
}

static void test_incremental_check_value(void)
{
    TEST_ASSERT_EQUAL_HEX16(0x29B1U, crc_by_bytes((const uint8_t *)"123456789", 9U));
}

static void test_incremental_equals_full_buffer_for_every_length(void)
{
    uint8_t data[300];

    for (size_t i = 0U; i < sizeof data; i++) {
        data[i] = (uint8_t)(i * 37U + 11U);
    }

    for (size_t length = 0U; length <= sizeof data; length++) {
        TEST_ASSERT_EQUAL_HEX16(crc16_ccitt(data, length), crc_by_bytes(data, length));
    }
}

int main(void)
{
    UNITY_BEGIN();

    RUN_TEST(test_empty_input_returns_initial_value);
    RUN_TEST(test_ascii_1);
    RUN_TEST(test_ascii_123456789_check_value);

    RUN_TEST(test_frame_ping_request);
    RUN_TEST(test_frame_ping_response_ok);
    RUN_TEST(test_frame_set_angle_90_request);
    RUN_TEST(test_frame_set_angle_response_ok);
    RUN_TEST(test_frame_set_angle_200_request);
    RUN_TEST(test_frame_set_angle_response_out_of_range);
    RUN_TEST(test_frame_get_angle_request);
    RUN_TEST(test_frame_get_angle_response_90);
    RUN_TEST(test_frame_get_status_request);
    RUN_TEST(test_frame_get_status_response);
    RUN_TEST(test_frame_set_limits_30_150_request);
    RUN_TEST(test_frame_set_limits_response_ok);
    RUN_TEST(test_frame_unknown_command_request);
    RUN_TEST(test_frame_unknown_command_response);

    RUN_TEST(test_every_single_bit_flip_changes_crc);
    RUN_TEST(test_byte_order_changes_crc);

    RUN_TEST(test_binary_0x00_and_0xFF);
    RUN_TEST(test_long_runs_of_0x00_and_0xFF);
    RUN_TEST(test_all_256_byte_values);

    RUN_TEST(test_incremental_empty_input_is_initial_value);
    RUN_TEST(test_incremental_check_value);
    RUN_TEST(test_incremental_equals_full_buffer_for_every_length);

    return UNITY_END();
}
