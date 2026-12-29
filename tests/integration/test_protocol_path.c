#include "dispatcher.h"
#include "parser.h"
#include "ring_buffer.h"
#include "unity.h"

#include <string.h>

/*
 * Software integration test on the host: request bytes -> ring buffer -> parser
 * -> dispatcher -> serializer -> response bytes. No UART, ISR, timer or servo:
 * those are Stage 7. Frames were computed with Python's binascii.crc_hqx.
 */

/* ----- Test doubles ----- */

static unsigned servo_calls;
static uint8_t servo_argument;
static uint32_t uart_errors;

static void servo_spy(uint8_t angle)
{
    servo_calls++;
    servo_argument = angle;
}

/* The dropped count is the real ring buffer's; the UART count is simulated. */
static void diagnostics(void *user, DiagnosticCounters *counters)
{
    counters->dropped_bytes = ring_buffer_get_dropped((const RingBuffer *)user);
    counters->uart_errors = uart_errors;
}

/* ----- Harness: what a main loop will do in Stage 7 ----- */

static RingBuffer rx;
static PacketParser parser;
static DispatcherContext context;
static uint8_t tx[256];
static size_t tx_length;
static unsigned packets_dispatched;
static uint32_t now_ms;

static void drain(void)
{
    uint8_t byte;
    ProtocolPacket request;
    ProtocolPacket response;

    while (ring_buffer_pop(&rx, &byte)) {
        if (!parser_feed_byte(&parser, byte, now_ms++, &request)) {
            continue;
        }
        packets_dispatched++;
        if (dispatcher_handle(&context, &request, &response) == DISPATCH_RESPONSE) {
            tx_length += protocol_serialize(&response, &tx[tx_length], sizeof tx - tx_length);
        }
    }
}

static void receive(const uint8_t *bytes, size_t length)
{
    for (size_t i = 0U; i < length; i++) {
        (void)ring_buffer_push(&rx, bytes[i]);
    }
}

static void exchange(const uint8_t *bytes, size_t length)
{
    tx_length = 0U;
    receive(bytes, length);
    drain();
}

#define EXCHANGE(request) exchange((request), sizeof(request))
#define CHECK_TX(expected)                                        \
    do {                                                          \
        TEST_ASSERT_EQUAL_UINT(sizeof(expected), tx_length);      \
        TEST_ASSERT_EQUAL_HEX8_ARRAY((expected), tx, tx_length);  \
    } while (0)

static void check_state(uint8_t current, uint8_t min, uint8_t max, unsigned calls)
{
    TEST_ASSERT_EQUAL_UINT8(current, context.current_angle);
    TEST_ASSERT_EQUAL_UINT8(min, context.min_angle);
    TEST_ASSERT_EQUAL_UINT8(max, context.max_angle);
    TEST_ASSERT_EQUAL_UINT(calls, servo_calls);
    TEST_ASSERT_TRUE(min <= current && current <= max && max <= 180U);
}

void setUp(void)
{
    const DispatcherDependencies deps = {servo_spy, diagnostics, &rx};

    servo_calls = 0U;
    servo_argument = 0U;
    uart_errors = 0U;
    tx_length = 0U;
    packets_dispatched = 0U;
    now_ms = 0U;
    ring_buffer_init(&rx);
    parser_init(&parser, PARSER_DEFAULT_TIMEOUT_MS);
    TEST_ASSERT_TRUE(dispatcher_init(&context, &deps));
}

void tearDown(void) {}

static const uint8_t PING[] = {0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D};
static const uint8_t PING_OK[] = {0xAA, 0x55, 0x01, 0x83, 0x00, 0x67, 0xB5};
static const uint8_t SET_90[] = {0xAA, 0x55, 0x01, 0x01, 0x5A, 0x22, 0x33};
static const uint8_t SET_110[] = {0xAA, 0x55, 0x01, 0x01, 0x6E, 0xF5, 0x45};
static const uint8_t SET_150[] = {0xAA, 0x55, 0x01, 0x01, 0x96, 0xE2, 0x2B};
static const uint8_t LIMITS_30_120[] = {0xAA, 0x55, 0x02, 0x05, 0x1E, 0x78, 0xBB, 0x5D};
static const uint8_t GET_ANGLE[] = {0xAA, 0x55, 0x00, 0x02, 0x4D, 0x3D};
static const uint8_t GET_STATUS[] = {0xAA, 0x55, 0x00, 0x04, 0x8B, 0x5D};
static const uint8_t SET_OK[] = {0xAA, 0x55, 0x01, 0x81, 0x00, 0x05, 0xD3};
static const uint8_t SET_OOR[] = {0xAA, 0x55, 0x01, 0x81, 0x03, 0x66, 0xE3};
static const uint8_t LIMITS_OK[] = {0xAA, 0x55, 0x01, 0x85, 0x00, 0xC1, 0x1F};
static const uint8_t ANGLE_110[] = {0xAA, 0x55, 0x02, 0x82, 0x00, 0x6E, 0xFA, 0xB1};
/* Limits 30..120, 0 dropped bytes, UART error count 0x01020304. */
static const uint8_t STATUS_REPLY[] = {0xAA, 0x55, 0x0B, 0x84, 0x00, 0x1E, 0x78, 0x00, 0x00,
                                       0x00, 0x00, 0x04, 0x03, 0x02, 0x01, 0x22, 0x81};

/* TC-PROTO-031: stateful sequence, each step depends on the ones before it. */
static void test_command_sequence(void)
{
    uart_errors = 0x01020304U;

    EXCHANGE(SET_90);
    CHECK_TX(SET_OK);
    check_state(90U, 0U, 180U, 1U);
    TEST_ASSERT_EQUAL_UINT8(90U, servo_argument);

    EXCHANGE(LIMITS_30_120);
    CHECK_TX(LIMITS_OK);
    check_state(90U, 30U, 120U, 1U);

    EXCHANGE(SET_150);
    CHECK_TX(SET_OOR);
    check_state(90U, 30U, 120U, 1U);

    EXCHANGE(SET_110);
    CHECK_TX(SET_OK);
    check_state(110U, 30U, 120U, 2U);
    TEST_ASSERT_EQUAL_UINT8(110U, servo_argument);

    EXCHANGE(GET_ANGLE);
    CHECK_TX(ANGLE_110);
    check_state(110U, 30U, 120U, 2U);

    EXCHANGE(GET_STATUS);
    CHECK_TX(STATUS_REPLY);
    check_state(110U, 30U, 120U, 2U);
}

/* TC-PROTO-005: every single-bit error in a request. */
static void test_corrupted_frames_never_reach_the_dispatcher(void)
{
    for (size_t bit = 0U; bit < 8U * sizeof SET_90; bit++) {
        uint8_t frame[sizeof SET_90];

        setUp();
        memcpy(frame, SET_90, sizeof frame);
        frame[bit / 8U] ^= (uint8_t)(1U << (bit % 8U));
        EXCHANGE(frame);
        TEST_ASSERT_EQUAL_UINT(0U, packets_dispatched);
        TEST_ASSERT_EQUAL_UINT(0U, tx_length);
        check_state(135U, 0U, 180U, 0U);
    }
}

static void test_incomplete_frame_gives_no_response(void)
{
    for (size_t length = 0U; length < sizeof SET_90; length++) {
        setUp();
        exchange(SET_90, length);
        TEST_ASSERT_EQUAL_UINT(0U, packets_dispatched);
        TEST_ASSERT_EQUAL_UINT(0U, tx_length);
        check_state(135U, 0U, 180U, 0U);
    }
}

static void test_invalid_frame_length_gives_no_response(void)
{
    static const uint8_t bad[] = {0xAA, 0x55, 0x21, 0x01, 0x5A};

    EXCHANGE(bad);
    TEST_ASSERT_EQUAL_UINT(0U, packets_dispatched);
    TEST_ASSERT_EQUAL_UINT(0U, tx_length);
    EXCHANGE(PING);
    CHECK_TX(PING_OK);
}

/* TC-PROTO-008: a good frame with the wrong length for its command. */
static void test_wrong_command_length_is_answered(void)
{
    static const uint8_t two_args[] = {0xAA, 0x55, 0x02, 0x01, 0x5A, 0x5B, 0x72, 0x54};
    static const uint8_t reply[] = {0xAA, 0x55, 0x01, 0x81, 0x02, 0x47, 0xF3};

    EXCHANGE(two_args);
    CHECK_TX(reply);
    check_state(135U, 0U, 180U, 0U);
}

/* TC-PROTO-022: feeding our own replies back must not start a loop. */
static void test_incoming_responses_do_not_loop(void)
{
    EXCHANGE(SET_OK);
    TEST_ASSERT_EQUAL_UINT(1U, packets_dispatched);
    TEST_ASSERT_EQUAL_UINT(0U, tx_length);
    EXCHANGE(STATUS_REPLY);
    TEST_ASSERT_EQUAL_UINT(0U, tx_length);

    EXCHANGE(PING);
    CHECK_TX(PING_OK);
    EXCHANGE(PING_OK);
    TEST_ASSERT_EQUAL_UINT(0U, tx_length);
    check_state(135U, 0U, 180U, 0U);
}

/* TC-PROTO-027: both frames queued before either is processed. */
static void test_back_to_back_requests(void)
{
    uint8_t expected[sizeof SET_OK + sizeof ANGLE_110];

    tx_length = 0U;
    receive(SET_110, sizeof SET_110);
    receive(GET_ANGLE, sizeof GET_ANGLE);
    drain();
    memcpy(expected, SET_OK, sizeof SET_OK);
    memcpy(&expected[sizeof SET_OK], ANGLE_110, sizeof ANGLE_110);
    CHECK_TX(expected);
}

/* TC-PROTO-025 (dropped bytes): a real overflow is reported and wraps to 0. */
static void test_ring_buffer_overflow_is_reported(void)
{
    static const uint8_t three_dropped[] = {0xAA, 0x55, 0x0B, 0x84, 0x00, 0x00, 0xB4, 0x03,
                                            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    uint8_t filler[(RING_BUFFER_SIZE - 1U) + 3U] = {0};

    EXCHANGE(filler); /* 63 fit, 3 are dropped */
    EXCHANGE(GET_STATUS);
    TEST_ASSERT_EQUAL_UINT(17U, tx_length);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(three_dropped, tx, sizeof three_dropped);

    atomic_store(&rx.dropped_bytes, 0xFFFFFFFFU);
    EXCHANGE(filler); /* 0xFFFFFFFF + 3 */
    TEST_ASSERT_EQUAL_UINT32(2U, ring_buffer_get_dropped(&rx));
}

/* TC-PROTO-002: the example frames of section 7 of the specification. */
static const struct {
    size_t size;
    uint8_t bytes[18];
} SPEC_FRAMES[] = {
    /* PING request */
    {6U, {0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D}},
    /* PING response, OK */
    {7U, {0xAA, 0x55, 0x01, 0x83, 0x00, 0x67, 0xB5}},
    /* SET_ANGLE 90 request */
    {7U, {0xAA, 0x55, 0x01, 0x01, 0x5A, 0x22, 0x33}},
    /* SET_ANGLE response, OK */
    {7U, {0xAA, 0x55, 0x01, 0x81, 0x00, 0x05, 0xD3}},
    /* SET_ANGLE 200 request */
    {7U, {0xAA, 0x55, 0x01, 0x01, 0xC8, 0xD9, 0x90}},
    /* SET_ANGLE response, OUT_OF_RANGE */
    {7U, {0xAA, 0x55, 0x01, 0x81, 0x03, 0x66, 0xE3}},
    /* GET_ANGLE request */
    {6U, {0xAA, 0x55, 0x00, 0x02, 0x4D, 0x3D}},
    /* GET_ANGLE response, OK, 90 */
    {8U, {0xAA, 0x55, 0x02, 0x82, 0x00, 0x5A, 0x2D, 0xC7}},
    /* GET_STATUS request */
    {6U, {0xAA, 0x55, 0x00, 0x04, 0x8B, 0x5D}},
    /* GET_STATUS response, OK, limits 0..180, 5 dropped, 1 UART error */
    {17U, {0xAA, 0x55, 0x0B, 0x84, 0x00, 0x00, 0xB4, 0x05, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0xD3, 0xA2}},
    /* SET_LIMITS 30..150 request */
    {8U, {0xAA, 0x55, 0x02, 0x05, 0x1E, 0x96, 0x5B, 0x41}},
    /* SET_LIMITS response, OK */
    {7U, {0xAA, 0x55, 0x01, 0x85, 0x00, 0xC1, 0x1F}},
    /* Unknown command `0x10` request */
    {6U, {0xAA, 0x55, 0x00, 0x10, 0x3E, 0x0F}},
    /* Unknown command response */
    {7U, {0xAA, 0x55, 0x01, 0x90, 0x01, 0x66, 0xF3}},
};

static void test_specification_frames_parse_and_serialize(void)
{
    for (size_t f = 0U; f < sizeof SPEC_FRAMES / sizeof SPEC_FRAMES[0]; f++) {
        ProtocolPacket decoded;
        uint8_t encoded[PROTOCOL_MAX_FRAME];
        size_t reported = 0U;

        parser_reset(&parser);
        for (size_t i = 0U; i < SPEC_FRAMES[f].size; i++) {
            if (parser_feed_byte(&parser, SPEC_FRAMES[f].bytes[i], now_ms++, &decoded)) {
                reported++;
            }
        }
        TEST_ASSERT_EQUAL_UINT(1U, reported);
        TEST_ASSERT_EQUAL_UINT(SPEC_FRAMES[f].size,
                               protocol_serialize(&decoded, encoded, sizeof encoded));
        TEST_ASSERT_EQUAL_HEX8_ARRAY(SPEC_FRAMES[f].bytes, encoded, SPEC_FRAMES[f].size);
    }
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_specification_frames_parse_and_serialize);
    RUN_TEST(test_command_sequence);
    RUN_TEST(test_corrupted_frames_never_reach_the_dispatcher);
    RUN_TEST(test_incomplete_frame_gives_no_response);
    RUN_TEST(test_invalid_frame_length_gives_no_response);
    RUN_TEST(test_wrong_command_length_is_answered);
    RUN_TEST(test_incoming_responses_do_not_loop);
    RUN_TEST(test_back_to_back_requests);
    RUN_TEST(test_ring_buffer_overflow_is_reported);
    return UNITY_END();
}
