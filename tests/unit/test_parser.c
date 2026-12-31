#include "protocol/parser.h"
#include "unity.h"

#include <string.h>

/*
 * CRC bytes in these vectors come from Python's binascii.crc_hqx(data, 0xFFFF),
 * not from the C code under test. TC-PROTO-nnn refers to the test matrix in
 * docs/protocol/protocol_specification.md.
 */

#define TIMEOUT PARSER_DEFAULT_TIMEOUT_MS
#define UNTOUCHED 0xEEU

static PacketParser parser;
static ProtocolPacket packet;
/* Test time: feed() must not let it run backwards between calls. */
static uint32_t clock_ms;

void setUp(void)
{
    parser_init(&parser, TIMEOUT);
    memset(&packet, UNTOUCHED, sizeof packet);
    clock_ms = 0U;
}

void tearDown(void) {}

static const uint8_t PING[] = {0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D};
static const uint8_t SET_90[] = {0xAA, 0x55, 0x01, 0x01, 0x5A, 0x22, 0x33};
static const uint8_t MAX_32[] = {
    0xAA, 0x55, 0x20, 0x20, 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08,
    0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15,
    0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x25, 0x64};
/* Payload holds AA 55, a whole PING frame and another AA 55. */
static const uint8_t EMBEDDED[] = {0xAA, 0x55, 0x0A, 0x01, 0x11, 0xAA, 0x55, 0x00,
                                   0x03, 0x6C, 0x2D, 0xAA, 0x55, 0x22, 0xC5, 0x13};
/* SET_ANGLE with two argument bytes: valid frame, invalid command. */
static const uint8_t TWO_ARGS[] = {0xAA, 0x55, 0x02, 0x01, 0x5A, 0x5B, 0x72, 0x54};
/* Command 0xAA with payload AA 55. */
static const uint8_t AA_FIELDS[] = {0xAA, 0x55, 0x02, 0xAA, 0xAA, 0x55, 0x10, 0xEB};
/* Valid frame whose CRC high byte is 0xAA. */
static const uint8_t CRC_HIGH_AA[] = {0xAA, 0x55, 0x01, 0x01, 0x17, 0x4B, 0xAA};

/* Feed bytes 1 ms apart from start_ms. Returns the number of packets reported. */
static int feed_at(PacketParser *p, ProtocolPacket *out, const uint8_t *data,
                   size_t length, uint32_t start_ms)
{
    int packets = 0;

    for (size_t i = 0U; i < length; i++) {
        if (parser_feed_byte(p, data[i], start_ms + (uint32_t)i, out)) {
            packets++;
        }
    }
    return packets;
}

static int feed(const uint8_t *data, size_t length)
{
    const uint32_t start_ms = clock_ms;

    clock_ms += (uint32_t)length;
    return feed_at(&parser, &packet, data, length, start_ms);
}

#define FEED(frame) feed((frame), sizeof(frame))

/* The packet must equal what the wire frame carries. */
static void check_packet(const ProtocolPacket *out, const uint8_t *frame)
{
    TEST_ASSERT_EQUAL_UINT8(frame[2], out->length);
    TEST_ASSERT_EQUAL_HEX8(frame[3], out->command_id);
    for (size_t i = 0U; i < PROTOCOL_MAX_PAYLOAD; i++) {
        TEST_ASSERT_EQUAL_HEX8(i < frame[2] ? frame[4U + i] : 0U, out->payload[i]);
    }
}

static void check_untouched(void)
{
    const uint8_t *bytes = (const uint8_t *)&packet;

    for (size_t i = 0U; i < sizeof packet; i++) {
        TEST_ASSERT_EQUAL_HEX8(UNTOUCHED, bytes[i]);
    }
}

/* ----- Valid frames (scenarios 1-4, 11, 15, 24) ----- */

static void test_valid_ping(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(PING));
    check_packet(&packet, PING);
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, parser.state);
}

static void test_valid_set_angle(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(SET_90));
    check_packet(&packet, SET_90);
}

/* TC-PROTO-003: payload of 0 bytes skips the payload state. */
static void test_empty_payload_goes_from_command_to_crc(void)
{
    feed(PING, 4U);
    TEST_ASSERT_EQUAL_INT(PARSER_READ_CRC_LOW, parser.state);
}

/* TC-PROTO-003: payload of 32 bytes. */
static void test_max_payload_accepted(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(MAX_32));
    check_packet(&packet, MAX_32);
}

/* A shorter frame must not expose bytes of the one before it. */
static void test_no_stale_payload_after_longer_frame(void)
{
    FEED(MAX_32);
    TEST_ASSERT_EQUAL_INT(1, FEED(SET_90));
    check_packet(&packet, SET_90);
}

/* TC-PROTO-027 (parser part): back to back, no gap. */
static void test_consecutive_frames(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(PING));
    check_packet(&packet, PING);
    TEST_ASSERT_EQUAL_INT(1, FEED(SET_90));
    check_packet(&packet, SET_90);
    TEST_ASSERT_EQUAL_INT(1, FEED(PING));
    check_packet(&packet, PING);
}

static void test_packet_survives_later_input_until_next_frame(void)
{
    FEED(SET_90);
    TEST_ASSERT_EQUAL_INT(0, feed(MAX_32, sizeof MAX_32 - 1U));
    check_packet(&packet, SET_90);
}

static void test_header_inside_payload_does_not_restart(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(EMBEDDED));
    check_packet(&packet, EMBEDDED);
}

static void test_header_values_in_command_and_payload(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(AA_FIELDS));
    check_packet(&packet, AA_FIELDS);
}

static void test_semantically_invalid_arguments_are_accepted(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(TWO_ARGS));
    check_packet(&packet, TWO_ARGS);
}

/* TC-PROTO-002 (parse part): the 14 example frames of section 7. */
static void test_all_specification_frames(void)
{
    static const struct {
        uint8_t size;
        uint8_t bytes[17];
    } frames[] = {
        {6, {0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D}},
        {7, {0xAA, 0x55, 0x01, 0x83, 0x00, 0x67, 0xB5}},
        {7, {0xAA, 0x55, 0x01, 0x01, 0x5A, 0x22, 0x33}},
        {7, {0xAA, 0x55, 0x01, 0x81, 0x00, 0x05, 0xD3}},
        {7, {0xAA, 0x55, 0x01, 0x01, 0xC8, 0xD9, 0x90}},
        {7, {0xAA, 0x55, 0x01, 0x81, 0x03, 0x66, 0xE3}},
        {6, {0xAA, 0x55, 0x00, 0x02, 0x4D, 0x3D}},
        {8, {0xAA, 0x55, 0x02, 0x82, 0x00, 0x5A, 0x2D, 0xC7}},
        {6, {0xAA, 0x55, 0x00, 0x04, 0x8B, 0x5D}},
        {17, {0xAA, 0x55, 0x0B, 0x84, 0x00, 0x00, 0xB4, 0x05, 0x00, 0x00, 0x00,
              0x01, 0x00, 0x00, 0x00, 0xD3, 0xA2}},
        {8, {0xAA, 0x55, 0x02, 0x05, 0x1E, 0x96, 0x5B, 0x41}},
        {7, {0xAA, 0x55, 0x01, 0x85, 0x00, 0xC1, 0x1F}},
        {6, {0xAA, 0x55, 0x00, 0x10, 0x3E, 0x0F}},
        {7, {0xAA, 0x55, 0x01, 0x90, 0x01, 0x66, 0xF3}},
    };

    for (size_t i = 0U; i < sizeof frames / sizeof frames[0]; i++) {
        TEST_ASSERT_EQUAL_INT(1, feed(frames[i].bytes, frames[i].size));
        check_packet(&packet, frames[i].bytes);
    }
}

/* ----- Length (scenarios 5, 6, 13), TC-PROTO-004 ----- */

static void check_length_rejected(uint8_t length)
{
    const uint8_t start[] = {0xAA, 0x55, length};

    TEST_ASSERT_EQUAL_INT(0, FEED(start));
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, parser.state);
    check_untouched();
    TEST_ASSERT_EQUAL_INT(1, FEED(PING));
    check_packet(&packet, PING);
}

static void test_length_33_rejected_then_recovers(void) { check_length_rejected(33U); }

static void test_length_255_rejected_then_recovers(void) { check_length_rejected(255U); }

/* The rejected length byte is itself the start of the next header. */
static void test_rejected_length_0xAA_reused_as_header(void)
{
    const uint8_t data[] = {0xAA, 0x55, 0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D};

    TEST_ASSERT_EQUAL_INT(1, FEED(data));
    check_packet(&packet, PING);
}

/* ----- CRC (scenarios 7, 8, 14, 16, 17), TC-PROTO-005 ----- */

static void test_corrupted_crc_rejected_then_recovers(void)
{
    const uint8_t bad[] = {0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2E};

    TEST_ASSERT_EQUAL_INT(0, FEED(bad));
    check_untouched();
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, parser.state);
    TEST_ASSERT_EQUAL_INT(1, FEED(PING));
}

/* Wire order is low byte first: 6C 2D means 0x2D6C. */
static void test_swapped_crc_bytes_rejected(void)
{
    const uint8_t swapped[] = {0xAA, 0x55, 0x00, 0x03, 0x2D, 0x6C};

    TEST_ASSERT_EQUAL_INT(0, FEED(swapped));
    check_untouched();
}

static void test_crc_decoded_little_endian(void)
{
    FEED(PING);
    TEST_ASSERT_EQUAL_HEX16(0x2D6CU, parser.received_crc);
}

/* Each bit of Length, Command ID, payload and CRC, one at a time. */
static void test_every_single_bit_flip_is_rejected(void)
{
    for (size_t i = 2U; i < sizeof SET_90; i++) {
        for (uint8_t bit = 0U; bit < 8U; bit++) {
            uint8_t bad[sizeof SET_90];

            memcpy(bad, SET_90, sizeof bad);
            bad[i] ^= (uint8_t)(1U << bit);

            setUp();
            TEST_ASSERT_EQUAL_INT(0, FEED(bad));
            check_untouched();

            /* A longer Length leaves a partial frame: the timeout clears it. */
            parser_check_timeout(&parser, 1000U);
            TEST_ASSERT_EQUAL_INT(1, feed_at(&parser, &packet, PING, sizeof PING, 1000U));
        }
    }
}

static void test_bad_crc_high_byte_0xAA_reused_as_header(void)
{
    /* PING with a wrong CRC high byte, 0xAA, which then starts a new frame. */
    const uint8_t data[] = {0xAA, 0x55, 0x00, 0x03, 0x6C, 0xAA,
                            0x55, 0x00, 0x03, 0x6C, 0x2D};

    TEST_ASSERT_EQUAL_INT(1, FEED(data));
    check_packet(&packet, PING);
}

static void test_good_frame_crc_high_0xAA_is_not_reused(void)
{
    TEST_ASSERT_EQUAL_INT(1, FEED(CRC_HIGH_AA));
    check_packet(&packet, CRC_HIGH_AA);
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, parser.state);
}

static void test_nothing_reported_before_last_byte(void)
{
    for (size_t i = 0U; i + 1U < sizeof MAX_32; i++) {
        TEST_ASSERT_FALSE(parser_feed_byte(&parser, MAX_32[i], (uint32_t)i, &packet));
        check_untouched();
    }
    TEST_ASSERT_TRUE(parser_feed_byte(&parser, MAX_32[sizeof MAX_32 - 1U],
                                      (uint32_t)(sizeof MAX_32 - 1U), &packet));
}

/* ----- Header search (scenarios 9, 10) ----- */

/* TC-PROTO-006 */
static void test_noise_before_header(void)
{
    const uint8_t noise[] = {0x00, 0xFF, 0x55, 0x13, 0xAA, 0x00, 0x55, 0x01};

    TEST_ASSERT_EQUAL_INT(0, FEED(noise));
    TEST_ASSERT_EQUAL_INT(1, FEED(PING));
    check_packet(&packet, PING);
}

static void test_overlapping_header(void)
{
    const uint8_t data[] = {0xAA, 0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D};

    TEST_ASSERT_EQUAL_INT(1, FEED(data));
    check_packet(&packet, PING);
}

static void test_repeated_0xAA_stays_waiting_for_0x55(void)
{
    const uint8_t data[] = {0xAA, 0xAA, 0xAA};

    FEED(data);
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_55, parser.state);
}

/* ----- Timeout (scenarios 12, 18, 19, 20), reset (21) ----- */

/* Feed the first count bytes of PING, the last one at exactly last_ms. */
static void start_ping(size_t count, uint32_t last_ms)
{
    feed_at(&parser, &packet, PING, count, last_ms - (uint32_t)(count - 1U));
}

static bool finish_ping(size_t from, uint32_t start_ms)
{
    return feed_at(&parser, &packet, &PING[from], sizeof PING - from, start_ms) == 1;
}

static void test_truncated_frame_dropped_by_idle_timeout(void)
{
    feed(MAX_32, 10U);
    TEST_ASSERT_TRUE(parser_check_timeout(&parser, 500U));
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, parser.state);
    TEST_ASSERT_EQUAL_INT(1, feed_at(&parser, &packet, PING, sizeof PING, 501U));
}

static void test_timeout_just_below_threshold_keeps_frame(void)
{
    start_ping(3U, 1000U);
    TEST_ASSERT_FALSE(parser_check_timeout(&parser, 1000U + TIMEOUT - 1U));
    TEST_ASSERT_TRUE(finish_ping(3U, 1000U + TIMEOUT - 1U));
}

static void test_timeout_at_threshold_drops_frame(void)
{
    start_ping(3U, 1000U);
    TEST_ASSERT_TRUE(parser_check_timeout(&parser, 1000U + TIMEOUT));
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, parser.state);
}

static void test_byte_just_below_threshold_continues_frame(void)
{
    start_ping(3U, 1000U);
    TEST_ASSERT_TRUE(finish_ping(3U, 1000U + TIMEOUT - 1U));
}

static void test_late_byte_is_processed_as_new_input(void)
{
    start_ping(3U, 1000U);
    /* A whole PING whose first byte arrives exactly at the threshold. */
    TEST_ASSERT_EQUAL_INT(
        1, feed_at(&parser, &packet, PING, sizeof PING, 1000U + TIMEOUT));
    check_packet(&packet, PING);
}

/* The limit is between bytes, not on the whole frame. */
static void test_slow_frame_within_inter_byte_limit(void)
{
    uint32_t now = 0U;
    int packets = 0;

    for (size_t i = 0U; i < sizeof MAX_32; i++) {
        now += TIMEOUT - 1U;
        TEST_ASSERT_FALSE(parser_check_timeout(&parser, now));
        packets += parser_feed_byte(&parser, MAX_32[i], now, &packet) ? 1 : 0;
    }
    TEST_ASSERT_EQUAL_INT(1, packets);
}

static void test_timeout_also_applies_after_first_header_byte(void)
{
    start_ping(1U, 0U);
    TEST_ASSERT_TRUE(parser_check_timeout(&parser, TIMEOUT));
}

static void test_no_timeout_while_idle(void)
{
    TEST_ASSERT_FALSE(parser_check_timeout(&parser, 100000U));
    FEED(PING);
    TEST_ASSERT_FALSE(parser_check_timeout(&parser, 100000U));
}

static void test_configured_timeout_is_used(void)
{
    parser_init(&parser, 100U);
    start_ping(3U, 0U);
    TEST_ASSERT_FALSE(parser_check_timeout(&parser, 99U));
    TEST_ASSERT_TRUE(parser_check_timeout(&parser, 100U));
}

/* Last byte 0xFFFFFFF0; the counter wraps before the deadline at 0x00000004. */
static void test_timeout_across_timestamp_rollover(void)
{
    start_ping(3U, 0xFFFFFFF0U);
    TEST_ASSERT_FALSE(parser_check_timeout(&parser, 0xFFFFFFFFU));
    TEST_ASSERT_FALSE(parser_check_timeout(&parser, 0x00000003U));
    TEST_ASSERT_TRUE(parser_check_timeout(&parser, 0x00000004U));
}

static void test_frame_received_across_rollover(void)
{
    TEST_ASSERT_EQUAL_INT(1, feed_at(&parser, &packet, PING, sizeof PING, 0xFFFFFFFDU));
}

static void test_reset_during_partial_frame(void)
{
    feed(MAX_32, 10U);
    parser_reset(&parser);
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, parser.state);
    TEST_ASSERT_EQUAL_INT(0, feed(&MAX_32[10], sizeof MAX_32 - 10U));
    check_untouched();
    TEST_ASSERT_EQUAL_INT(1, FEED(PING));
}

/*
 * Documented limitation: without a gap, a truncated frame consumes the bytes
 * that follow it. The frame after the swallowed one is received.
 */
static void test_truncated_frame_without_gap_loses_next_frame(void)
{
    const uint8_t truncated[] = {0xAA, 0x55, 0x01, 0x01}; /* 3 bytes missing */

    FEED(truncated);
    TEST_ASSERT_EQUAL_INT(0, FEED(PING));
    check_untouched();
    TEST_ASSERT_EQUAL_INT(1, FEED(SET_90));
    check_packet(&packet, SET_90);
}

/* ----- Instances (scenario 22) ----- */

static void test_independent_instances(void)
{
    PacketParser other;
    ProtocolPacket other_packet;
    int mine = 0;
    int theirs = 0;

    parser_init(&other, TIMEOUT);

    for (size_t i = 0U; i < sizeof SET_90; i++) {
        mine += parser_feed_byte(&parser, SET_90[i], (uint32_t)i, &packet) ? 1 : 0;
        if (i < sizeof PING) {
            theirs += parser_feed_byte(&other, PING[i], (uint32_t)i, &other_packet) ? 1 : 0;
        }
    }

    TEST_ASSERT_EQUAL_INT(1, mine);
    TEST_ASSERT_EQUAL_INT(1, theirs);
    check_packet(&packet, SET_90);
    check_packet(&other_packet, PING);
}

int main(void)
{
    UNITY_BEGIN();

    RUN_TEST(test_valid_ping);
    RUN_TEST(test_valid_set_angle);
    RUN_TEST(test_empty_payload_goes_from_command_to_crc);
    RUN_TEST(test_max_payload_accepted);
    RUN_TEST(test_no_stale_payload_after_longer_frame);
    RUN_TEST(test_consecutive_frames);
    RUN_TEST(test_packet_survives_later_input_until_next_frame);
    RUN_TEST(test_header_inside_payload_does_not_restart);
    RUN_TEST(test_header_values_in_command_and_payload);
    RUN_TEST(test_semantically_invalid_arguments_are_accepted);
    RUN_TEST(test_all_specification_frames);

    RUN_TEST(test_length_33_rejected_then_recovers);
    RUN_TEST(test_length_255_rejected_then_recovers);
    RUN_TEST(test_rejected_length_0xAA_reused_as_header);

    RUN_TEST(test_corrupted_crc_rejected_then_recovers);
    RUN_TEST(test_swapped_crc_bytes_rejected);
    RUN_TEST(test_crc_decoded_little_endian);
    RUN_TEST(test_every_single_bit_flip_is_rejected);
    RUN_TEST(test_bad_crc_high_byte_0xAA_reused_as_header);
    RUN_TEST(test_good_frame_crc_high_0xAA_is_not_reused);
    RUN_TEST(test_nothing_reported_before_last_byte);

    RUN_TEST(test_noise_before_header);
    RUN_TEST(test_overlapping_header);
    RUN_TEST(test_repeated_0xAA_stays_waiting_for_0x55);

    RUN_TEST(test_truncated_frame_dropped_by_idle_timeout);
    RUN_TEST(test_timeout_just_below_threshold_keeps_frame);
    RUN_TEST(test_timeout_at_threshold_drops_frame);
    RUN_TEST(test_byte_just_below_threshold_continues_frame);
    RUN_TEST(test_late_byte_is_processed_as_new_input);
    RUN_TEST(test_slow_frame_within_inter_byte_limit);
    RUN_TEST(test_timeout_also_applies_after_first_header_byte);
    RUN_TEST(test_no_timeout_while_idle);
    RUN_TEST(test_configured_timeout_is_used);
    RUN_TEST(test_timeout_across_timestamp_rollover);
    RUN_TEST(test_frame_received_across_rollover);
    RUN_TEST(test_reset_during_partial_frame);
    RUN_TEST(test_truncated_frame_without_gap_loses_next_frame);

    RUN_TEST(test_independent_instances);

    return UNITY_END();
}
