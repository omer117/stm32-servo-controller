#include "protocol/dispatcher.h"
#include "unity.h"

#include <string.h>

/*
 * The dispatcher is tested with test doubles: a spy in place of the servo and a
 * stub in place of the diagnostic counters. TC-PROTO-nnn refers to the test
 * matrix in docs/protocol/protocol_specification.md.
 */

#define UNTOUCHED 0xEEU

/* ----- Test doubles ----- */

static unsigned servo_calls;
static uint8_t servo_argument;

static void servo_spy(uint8_t angle)
{
    servo_calls++;
    servo_argument = angle;
}

static void diagnostics_stub(void *user, DiagnosticCounters *counters)
{
    *counters = *(const DiagnosticCounters *)user;
}

/* ----- Fixture ----- */

static DiagnosticCounters counters;
static DispatcherContext context;
static ProtocolPacket response;
static DispatcherDependencies deps;

static void check_invariant(const DispatcherContext *c)
{
    TEST_ASSERT_TRUE(c->min_angle <= c->current_angle);
    TEST_ASSERT_TRUE(c->current_angle <= c->max_angle);
    TEST_ASSERT_TRUE(c->max_angle <= 180U);
}

void setUp(void)
{
    servo_calls = 0U;
    servo_argument = 0U;
    counters.dropped_bytes = 0U;
    counters.uart_errors = 0U;
    deps.set_angle = servo_spy;
    deps.read_diagnostics = diagnostics_stub;
    deps.diagnostics_user = &counters;
    TEST_ASSERT_TRUE(dispatcher_init(&context, &deps));
    memset(&response, UNTOUCHED, sizeof response);
}

void tearDown(void) { check_invariant(&context); }

static DispatchResult send_to(DispatcherContext *c, uint8_t id, uint8_t length, uint8_t a,
                              uint8_t b)
{
    ProtocolPacket request;

    memset(&request, 0, sizeof request);
    request.command_id = id;
    request.length = length;
    request.payload[0] = a;
    request.payload[1] = b;
    memset(&response, UNTOUCHED, sizeof response);
    return dispatcher_handle(c, &request, &response);
}

static DispatchResult send(uint8_t id, uint8_t length, uint8_t a, uint8_t b)
{
    return send_to(&context, id, length, a, b);
}

/* The response is exactly: ID, length, these payload bytes, then zeros. */
static void check_response(uint8_t id, const uint8_t *payload, uint8_t length)
{
    TEST_ASSERT_EQUAL_HEX8(id, response.command_id);
    TEST_ASSERT_EQUAL_UINT8(length, response.length);
    for (uint8_t i = 0U; i < PROTOCOL_MAX_PAYLOAD; i++) {
        TEST_ASSERT_EQUAL_HEX8(i < length ? payload[i] : 0U, response.payload[i]);
    }
}

static void check_status(uint8_t id, uint8_t status) { check_response(id, &status, 1U); }

static void check_state(uint8_t current, uint8_t min, uint8_t max)
{
    TEST_ASSERT_EQUAL_UINT8(current, context.current_angle);
    TEST_ASSERT_EQUAL_UINT8(min, context.min_angle);
    TEST_ASSERT_EQUAL_UINT8(max, context.max_angle);
}

static void set_angle_ok(uint8_t angle)
{
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x01U, 1U, angle, 0U));
    check_status(0x81U, STATUS_OK);
    check_invariant(&context);
}

static void set_limits_ok(uint8_t min, uint8_t max)
{
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x05U, 2U, min, max));
    check_status(0x85U, STATUS_OK);
    check_invariant(&context);
}

/* ----- Initialization ----- */

/* TC-PROTO-013, TC-PROTO-021 */
static void test_initial_state_and_no_servo_call(void)
{
    check_state(135U, 0U, 180U);
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
}

/* TC-PROTO-029: a missing dependency must not look like success. */
static void test_init_rejects_missing_dependencies(void)
{
    DispatcherDependencies bad = deps;
    DispatcherContext c;

    bad.set_angle = NULL;
    TEST_ASSERT_FALSE(dispatcher_init(&c, &bad));
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, send_to(&c, 0x01U, 1U, 90U, 0U));
    TEST_ASSERT_EQUAL_HEX8(UNTOUCHED, response.command_id);
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, send_to(&c, 0x03U, 0U, 0U, 0U));

    bad = deps;
    bad.read_diagnostics = NULL;
    TEST_ASSERT_FALSE(dispatcher_init(&c, &bad));
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, send_to(&c, 0x04U, 0U, 0U, 0U));
    TEST_ASSERT_EQUAL_HEX8(UNTOUCHED, response.command_id);
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, send_to(&c, 0x01U, 1U, 90U, 0U));

    TEST_ASSERT_FALSE(dispatcher_init(&c, NULL));
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, send_to(&c, 0x03U, 0U, 0U, 0U));
    TEST_ASSERT_FALSE(dispatcher_init(NULL, &deps));
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
}

static void test_null_or_aliased_packets_are_errors(void)
{
    ProtocolPacket p;

    memset(&p, 0, sizeof p);
    p.command_id = 0x01U;
    p.length = 1U;
    p.payload[0] = 90U;
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, dispatcher_handle(NULL, &p, &response));
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, dispatcher_handle(&context, NULL, &response));
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, dispatcher_handle(&context, &p, NULL));
    TEST_ASSERT_EQUAL_INT(DISPATCH_ERROR, dispatcher_handle(&context, &p, &p));
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_state(135U, 0U, 180U);
}

/* ----- Dispatch ----- */

/* TC-PROTO-007 */
static void test_unknown_commands(void)
{
    static const uint8_t ids[] = {0x00U, 0x06U, 0x10U, 0x7FU};

    for (size_t i = 0U; i < sizeof ids; i++) {
        TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(ids[i], 1U, 90U, 0U));
        check_status((uint8_t)(ids[i] | 0x80U), STATUS_UNKNOWN_CMD);
    }
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_state(135U, 0U, 180U);
}

/* TC-PROTO-022: every ID with bit 7 set, with plausible and wrong lengths. */
static void test_incoming_responses_are_ignored(void)
{
    for (unsigned id = 0x80U; id <= 0xFFU; id++) {
        for (uint8_t length = 0U; length <= 3U; length++) {
            TEST_ASSERT_EQUAL_INT(DISPATCH_IGNORED, send((uint8_t)id, length, 90U, 100U));
            TEST_ASSERT_EQUAL_HEX8(UNTOUCHED, response.command_id);
            TEST_ASSERT_EQUAL_HEX8(UNTOUCHED, response.length);
        }
    }
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_state(135U, 0U, 180U);
}

/* TC-PROTO-008: every length 0..32 except the right one, for every command. */
static void test_wrong_lengths(void)
{
    static const struct { uint8_t id; uint8_t length; } commands[] = {
        {0x01U, 1U}, {0x02U, 0U}, {0x03U, 0U}, {0x04U, 0U}, {0x05U, 2U}};

    for (size_t i = 0U; i < sizeof commands / sizeof commands[0]; i++) {
        for (uint8_t length = 0U; length <= PROTOCOL_MAX_PAYLOAD; length++) {
            if (length == commands[i].length) {
                continue;
            }
            /* 90, 100 would be valid arguments if the length were accepted. */
            TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(commands[i].id, length, 90U, 100U));
            check_status((uint8_t)(commands[i].id | 0x80U), STATUS_INVALID_LENGTH);
        }
    }
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_state(135U, 0U, 180U);
}

/* ----- SET_ANGLE / GET_ANGLE / PING ----- */

/* TC-PROTO-009 */
static void test_set_angle_accepts_range_ends(void)
{
    static const uint8_t angles[] = {0U, 1U, 90U, 179U, 180U};

    for (size_t i = 0U; i < sizeof angles; i++) {
        set_angle_ok(angles[i]);
        TEST_ASSERT_EQUAL_UINT(i + 1U, servo_calls);
        TEST_ASSERT_EQUAL_UINT8(angles[i], servo_argument);
        check_state(angles[i], 0U, 180U);
    }
}

/* TC-PROTO-009 */
static void test_set_angle_rejects_above_180(void)
{
    static const uint8_t angles[] = {181U, 200U, 255U};

    for (size_t i = 0U; i < sizeof angles; i++) {
        TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x01U, 1U, angles[i], 0U));
        check_status(0x81U, STATUS_OUT_OF_RANGE);
        check_state(135U, 0U, 180U);
    }
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
}

/* TC-PROTO-009: min-1, min, max, max+1. */
static void test_set_angle_respects_configured_limits(void)
{
    set_limits_ok(30U, 150U);

    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x01U, 1U, 29U, 0U));
    check_status(0x81U, STATUS_OUT_OF_RANGE);
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x01U, 1U, 151U, 0U));
    check_status(0x81U, STATUS_OUT_OF_RANGE);
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_state(135U, 30U, 150U);

    set_angle_ok(30U);
    set_angle_ok(150U);
    TEST_ASSERT_EQUAL_UINT(2U, servo_calls);
    check_state(150U, 30U, 150U);
}

/* TC-PROTO-010, TC-PROTO-021 */
static void test_get_angle_tracks_last_accepted_request(void)
{
    static const uint8_t initial[] = {STATUS_OK, 135U};
    static const uint8_t later[] = {STATUS_OK, 45U};

    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x02U, 0U, 0U, 0U));
    check_response(0x82U, initial, 2U);
    set_angle_ok(10U);
    set_angle_ok(45U);
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x01U, 1U, 181U, 0U));
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x02U, 0U, 0U, 0U));
    check_response(0x82U, later, 2U);
    TEST_ASSERT_EQUAL_UINT(2U, servo_calls);
}

/* TC-PROTO-011 */
static void test_ping_changes_nothing(void)
{
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x03U, 0U, 0U, 0U));
    check_status(0x83U, STATUS_OK);
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_state(135U, 0U, 180U);
}

/* ----- GET_STATUS ----- */

/* TC-PROTO-012: distinct bytes show both field order and byte order. */
static void test_get_status_little_endian(void)
{
    static const uint8_t expected[] = {STATUS_OK, 30U, 150U,
                                       0x78U, 0x56U, 0x34U, 0x12U,
                                       0xF0U, 0xDEU, 0xBCU, 0x9AU};

    set_limits_ok(30U, 150U);
    counters.dropped_bytes = 0x12345678U;
    counters.uart_errors = 0x9ABCDEF0U;
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x04U, 0U, 0U, 0U));
    check_response(0x84U, expected, 11U);
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_state(135U, 30U, 150U);
}

/* TC-PROTO-025 (dispatcher part): full-range values pass through unchanged. */
static void test_get_status_reads_counters_on_every_request(void)
{
    static const uint8_t full[] = {STATUS_OK, 0U, 180U, 0xFFU, 0xFFU, 0xFFU, 0xFFU,
                                   0xFFU, 0xFFU, 0xFFU, 0xFFU};
    static const uint8_t wrapped[] = {STATUS_OK, 0U, 180U, 0U, 0U, 0U, 0U, 0U, 0U, 0U, 0U};

    counters.dropped_bytes = 0xFFFFFFFFU;
    counters.uart_errors = 0xFFFFFFFFU;
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x04U, 0U, 0U, 0U));
    check_response(0x84U, full, 11U);
    counters.dropped_bytes++;
    counters.uart_errors++;
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x04U, 0U, 0U, 0U));
    check_response(0x84U, wrapped, 11U);
}

/* ----- SET_LIMITS ----- */

static void check_limits_rejected(uint8_t min, uint8_t max, uint8_t status)
{
    const uint8_t current = context.current_angle;
    const uint8_t old_min = context.min_angle;
    const uint8_t old_max = context.max_angle;
    const unsigned calls = servo_calls;

    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x05U, 2U, min, max));
    check_status(0x85U, status);
    check_state(current, old_min, old_max);
    TEST_ASSERT_EQUAL_UINT(calls, servo_calls);
}

static void test_set_limits_stores_without_moving(void)
{
    set_limits_ok(30U, 150U);
    check_state(135U, 30U, 150U);
    set_limits_ok(135U, 180U);
    set_limits_ok(0U, 135U);
    check_state(135U, 0U, 135U);
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
}

/* TC-PROTO-014 (a) */
static void test_set_limits_reversed(void)
{
    check_limits_rejected(150U, 30U, STATUS_OUT_OF_RANGE);
    check_limits_rejected(136U, 135U, STATUS_OUT_OF_RANGE);
}

/* TC-PROTO-014 (b) */
static void test_set_limits_above_180(void)
{
    check_limits_rejected(0U, 181U, STATUS_OUT_OF_RANGE);
    check_limits_rejected(181U, 181U, STATUS_OUT_OF_RANGE);
    check_limits_rejected(181U, 255U, STATUS_OUT_OF_RANGE);
    check_limits_rejected(0U, 255U, STATUS_OUT_OF_RANGE);
}

/* TC-PROTO-014 (c) */
static void test_set_limits_excluding_current_angle(void)
{
    check_limits_rejected(0U, 134U, STATUS_INVALID_STATE);
    check_limits_rejected(136U, 180U, STATUS_INVALID_STATE);
    check_limits_rejected(90U, 90U, STATUS_INVALID_STATE);
}

/* TC-PROTO-014 (d): values are judged before state. */
static void test_set_limits_invalid_and_excluding_is_out_of_range(void)
{
    check_limits_rejected(100U, 50U, STATUS_OUT_OF_RANGE);
    check_limits_rejected(140U, 200U, STATUS_OUT_OF_RANGE);
}

/* TC-PROTO-020 */
static void test_set_limits_equal(void)
{
    set_limits_ok(135U, 135U);
    check_state(135U, 135U, 135U);
    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send(0x01U, 1U, 134U, 0U));
    check_status(0x81U, STATUS_OUT_OF_RANGE);
    set_angle_ok(135U);
    TEST_ASSERT_EQUAL_UINT(1U, servo_calls);
}

/* Widening after narrowing works; rejected limits never stick. */
static void test_set_limits_can_widen_again(void)
{
    set_limits_ok(100U, 140U);
    check_limits_rejected(0U, 181U, STATUS_OUT_OF_RANGE);
    set_limits_ok(0U, 180U);
    set_angle_ok(0U);
}

/* ----- Instances ----- */

/* TC-PROTO-030 */
static void test_contexts_are_independent(void)
{
    DispatcherContext other;

    TEST_ASSERT_TRUE(dispatcher_init(&other, &deps));
    set_limits_ok(100U, 140U);
    set_angle_ok(120U);
    TEST_ASSERT_EQUAL_UINT8(135U, other.current_angle);
    TEST_ASSERT_EQUAL_UINT8(0U, other.min_angle);
    TEST_ASSERT_EQUAL_UINT8(180U, other.max_angle);

    TEST_ASSERT_EQUAL_INT(DISPATCH_RESPONSE, send_to(&other, 0x01U, 1U, 10U, 0U));
    check_status(0x81U, STATUS_OK);
    check_state(120U, 100U, 140U);
    check_invariant(&other);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_initial_state_and_no_servo_call);
    RUN_TEST(test_init_rejects_missing_dependencies);
    RUN_TEST(test_null_or_aliased_packets_are_errors);
    RUN_TEST(test_unknown_commands);
    RUN_TEST(test_incoming_responses_are_ignored);
    RUN_TEST(test_wrong_lengths);
    RUN_TEST(test_set_angle_accepts_range_ends);
    RUN_TEST(test_set_angle_rejects_above_180);
    RUN_TEST(test_set_angle_respects_configured_limits);
    RUN_TEST(test_get_angle_tracks_last_accepted_request);
    RUN_TEST(test_ping_changes_nothing);
    RUN_TEST(test_get_status_little_endian);
    RUN_TEST(test_get_status_reads_counters_on_every_request);
    RUN_TEST(test_set_limits_stores_without_moving);
    RUN_TEST(test_set_limits_reversed);
    RUN_TEST(test_set_limits_above_180);
    RUN_TEST(test_set_limits_excluding_current_angle);
    RUN_TEST(test_set_limits_invalid_and_excluding_is_out_of_range);
    RUN_TEST(test_set_limits_equal);
    RUN_TEST(test_set_limits_can_widen_again);
    RUN_TEST(test_contexts_are_independent);
    return UNITY_END();
}
