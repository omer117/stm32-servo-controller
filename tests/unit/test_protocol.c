#include "protocol.h"
#include "unity.h"

#include <string.h>

/*
 * Expected frames were computed with Python's binascii.crc_hqx(data, 0xFFFF),
 * not with the C code under test. TC-PROTO-nnn refers to the test matrix in
 * docs/protocol/protocol_specification.md.
 */

#define FILL 0xEEU

static uint8_t out[PROTOCOL_MAX_FRAME + 4U];
static ProtocolPacket packet;

void setUp(void)
{
    memset(out, FILL, sizeof out);
    memset(&packet, 0, sizeof packet);
}

void tearDown(void) {}

static const uint8_t EMPTY[] = {0xAA, 0x55, 0x00, 0x83, 0xE4, 0xBC};
static const uint8_t ONE[] = {0xAA, 0x55, 0x01, 0x81, 0x00, 0x05, 0xD3};
static const uint8_t MAX[] = {
    0xAA, 0x55, 0x20, 0x84, 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08,
    0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15,
    0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x85, 0x0C};

static void build(uint8_t id, uint8_t length)
{
    packet.command_id = id;
    packet.length = length;
    for (uint8_t i = 0U; i < PROTOCOL_MAX_PAYLOAD; i++) {
        packet.payload[i] = i;
    }
}

/* Everything from index 'from' to the end of out[] still holds the fill byte. */
static void check_untouched_from(size_t from)
{
    for (size_t i = from; i < sizeof out; i++) {
        TEST_ASSERT_EQUAL_HEX8(FILL, out[i]);
    }
}

static void check_frame(const uint8_t *expected, size_t size)
{
    TEST_ASSERT_EQUAL_UINT(size, protocol_serialize(&packet, out, sizeof out));
    TEST_ASSERT_EQUAL_HEX8_ARRAY(expected, out, size);
    check_untouched_from(size);
}

/* TC-PROTO-028 covers all tests in this file. */
static void test_zero_length_payload(void)
{
    build(0x83U, 0U);
    check_frame(EMPTY, sizeof EMPTY);
}

/* Header, length, command ID, payload and CRC low byte first. */
static void test_one_byte_payload(void)
{
    build(0x81U, 1U);
    check_frame(ONE, sizeof ONE);
}

static void test_max_payload(void)
{
    build(0x84U, 32U);
    check_frame(MAX, sizeof MAX);
    TEST_ASSERT_EQUAL_UINT(38U, PROTOCOL_MAX_FRAME);
}

static void test_exact_capacity_is_enough(void)
{
    build(0x81U, 1U);
    TEST_ASSERT_EQUAL_UINT(sizeof ONE, protocol_serialize(&packet, out, sizeof ONE));
    TEST_ASSERT_EQUAL_HEX8_ARRAY(ONE, out, sizeof ONE);
    check_untouched_from(sizeof ONE);
}

static void test_every_short_capacity_writes_nothing(void)
{
    build(0x84U, 32U);
    for (size_t capacity = 0U; capacity < sizeof MAX; capacity++) {
        TEST_ASSERT_EQUAL_UINT(0U, protocol_serialize(&packet, out, capacity));
        check_untouched_from(0U);
    }
}

static void test_length_above_32_writes_nothing(void)
{
    static const uint8_t lengths[] = {33U, 34U, 128U, 255U};

    for (size_t i = 0U; i < sizeof lengths; i++) {
        build(0x81U, 0U);
        packet.length = lengths[i];
        TEST_ASSERT_EQUAL_UINT(0U, protocol_serialize(&packet, out, 1000U));
        check_untouched_from(0U);
    }
}

static void test_null_arguments_fail(void)
{
    build(0x81U, 1U);
    TEST_ASSERT_EQUAL_UINT(0U, protocol_serialize(NULL, out, sizeof out));
    TEST_ASSERT_EQUAL_UINT(0U, protocol_serialize(&packet, NULL, sizeof out));
    check_untouched_from(0U);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_zero_length_payload);
    RUN_TEST(test_one_byte_payload);
    RUN_TEST(test_max_payload);
    RUN_TEST(test_exact_capacity_is_enough);
    RUN_TEST(test_every_short_capacity_writes_nothing);
    RUN_TEST(test_length_above_32_writes_nothing);
    RUN_TEST(test_null_arguments_fail);
    return UNITY_END();
}
