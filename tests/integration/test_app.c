#include "app/app.h"
#include "drivers/systick.h"
#include "drivers/uart.h"
#include "unity.h"

#include <string.h>

/*
 * The real application layer, UART interrupt body, ring buffer, parser,
 * dispatcher and serializer. Test doubles stand only for the hardware: the
 * USART registers, the servo, the clock, the transmitter and interrupt masking.
 * The irq_save/irq_restore doubles also let a test deliver an "interrupt" at a
 * chosen point of the main loop. Frames were computed with binascii.crc_hqx.
 */

#define SR_ORE  (1U << 3U)
#define SR_FE   (1U << 1U)
#define SR_RXNE (1U << 5U)

static AppContext app;
static USART_TypeDef usart;

static unsigned servo_calls;
static uint8_t servo_argument;
static uint8_t tx[512];
static size_t tx_length;
static uint32_t now_ms;
static uint32_t primask;
static uint32_t irq_nesting;
/*
 * Runs once, just before interrupts are masked, at a save with rx empty, after
 * skip_empty_saves such saves have been let through.
 */
static void (*interrupt_before_mask)(void);
static unsigned skip_empty_saves;
/* Arrives during the next transmission. */
static void (*during_transmit)(void);

static void set_angle(uint8_t angle)
{
    servo_calls++;
    servo_argument = angle;
}

static uint32_t millis(void) { return now_ms; }

static uint32_t irq_save(void)
{
    if (interrupt_before_mask != NULL && ring_buffer_is_empty(&app.rx) &&
        skip_empty_saves-- == 0U) {
        void (*pending)(void) = interrupt_before_mask;
        interrupt_before_mask = NULL;
        pending();
    }
    const uint32_t previous = primask;
    primask = 1U;
    irq_nesting++;
    return previous;
}

static void irq_restore(uint32_t state)
{
    primask = state;
    irq_nesting--;
}

static void transmit(const uint8_t *data, size_t length)
{
    TEST_ASSERT_EQUAL_UINT32_MESSAGE(0U, irq_nesting, "transmit with interrupts masked");
    TEST_ASSERT_TRUE(tx_length + length <= sizeof tx);
    memcpy(&tx[tx_length], data, length);
    tx_length += length;
    if (during_transmit != NULL) {
        void (*pending)(void) = during_transmit;
        during_transmit = NULL;
        pending();
    }
}

static const AppDependencies DEPS = {set_angle, millis,   uart_get_error_count,
                                     transmit,  irq_save, irq_restore};

static const uint8_t PING[] = {0xAA, 0x55, 0x00, 0x03, 0x6C, 0x2D};
static const uint8_t PING_OK[] = {0xAA, 0x55, 0x01, 0x83, 0x00, 0x67, 0xB5};
static const uint8_t SET_90[] = {0xAA, 0x55, 0x01, 0x01, 0x5A, 0x22, 0x33};
static const uint8_t SET_200[] = {0xAA, 0x55, 0x01, 0x01, 0xC8, 0xD9, 0x90};
static const uint8_t SET_OK[] = {0xAA, 0x55, 0x01, 0x81, 0x00, 0x05, 0xD3};
static const uint8_t SET_OOR[] = {0xAA, 0x55, 0x01, 0x81, 0x03, 0x66, 0xE3};
static const uint8_t SET_BAD_LENGTH[] = {0xAA, 0x55, 0x02, 0x01, 0x5A, 0x5B, 0x72, 0x54};
static const uint8_t BAD_LENGTH_REPLY[] = {0xAA, 0x55, 0x01, 0x81, 0x02, 0x47, 0xF3};
static const uint8_t GET_ANGLE[] = {0xAA, 0x55, 0x00, 0x02, 0x4D, 0x3D};
static const uint8_t ANGLE_135[] = {0xAA, 0x55, 0x02, 0x82, 0x00, 0x87, 0xFD, 0xDD};
static const uint8_t ANGLE_90[] = {0xAA, 0x55, 0x02, 0x82, 0x00, 0x5A, 0x2D, 0xC7};
static const uint8_t GET_STATUS[] = {0xAA, 0x55, 0x00, 0x04, 0x8B, 0x5D};
static const uint8_t LIMITS_30_150[] = {0xAA, 0x55, 0x02, 0x05, 0x1E, 0x96, 0x5B, 0x41};
static const uint8_t LIMITS_OK[] = {0xAA, 0x55, 0x01, 0x85, 0x00, 0xC1, 0x1F};
static const uint8_t UNKNOWN[] = {0xAA, 0x55, 0x00, 0x10, 0x3E, 0x0F};
static const uint8_t UNKNOWN_REPLY[] = {0xAA, 0x55, 0x01, 0x90, 0x01, 0x66, 0xF3};

/* ----- Delivering bytes through the real interrupt body ----- */

static void interrupt(uint32_t status, uint8_t data)
{
    TEST_ASSERT_EQUAL_UINT32_MESSAGE(0U, irq_nesting, "interrupt delivered while masked");
    usart.SR = status;
    usart.DR = data;
    uart_rx_handle(&usart);
}

static void receive(const uint8_t *bytes, size_t length)
{
    for (size_t i = 0U; i < length; i++) {
        interrupt(SR_RXNE, bytes[i]);
    }
}

/* Deliver with a chosen reception time, as the interrupt would have stored it. */
static void receive_at(const uint8_t *bytes, size_t length, uint32_t stamp)
{
    for (size_t i = 0U; i < length; i++) {
        TEST_ASSERT_TRUE(ring_buffer_push(&app.rx, bytes[i], stamp));
    }
}

static void poll_at(uint32_t time)
{
    now_ms = time;
    app_poll(&app);
}

#define RECEIVE(frame) receive((frame), sizeof(frame))
#define CHECK_TX(expected)                                       \
    do {                                                         \
        TEST_ASSERT_EQUAL_UINT(sizeof(expected), tx_length);     \
        TEST_ASSERT_EQUAL_HEX8_ARRAY((expected), tx, tx_length); \
        tx_length = 0U;                                          \
    } while (0)
#define CHECK_SILENT() TEST_ASSERT_EQUAL_UINT(0U, tx_length)

#define EXCHANGE(request, reply) \
    do {                         \
        RECEIVE(request);        \
        app_poll(&app);          \
        CHECK_TX(reply);         \
    } while (0)

void setUp(void)
{
    memset(&usart, 0, sizeof usart);
    memset(&app, 0xA5, sizeof app); /* app_init must not rely on zeroed memory */
    servo_calls = 0U;
    servo_argument = 0U;
    tx_length = 0U;
    primask = 0U;
    irq_nesting = 0U;
    interrupt_before_mask = NULL;
    skip_empty_saves = 0U;
    during_transmit = NULL;
    TEST_ASSERT_TRUE(app_init(&app, &DEPS));
    uart_rx_attach(&app.rx);
    now_ms = systick_millis();
}

void tearDown(void)
{
    TEST_ASSERT_EQUAL_UINT32(0U, irq_nesting);
}

/* ----- Start-up ----- */

static void test_startup_is_silent_and_reports_135(void)
{
    app_poll(&app);
    CHECK_SILENT();
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    EXCHANGE(GET_ANGLE, ANGLE_135);
}

static void test_init_rejects_missing_dependencies(void)
{
    for (unsigned missing = 0U; missing < 6U; missing++) {
        AppDependencies deps = DEPS;

        switch (missing) {
        case 0U: deps.set_angle = NULL; break;
        case 1U: deps.millis = NULL; break;
        case 2U: deps.uart_errors = NULL; break;
        case 3U: deps.transmit = NULL; break;
        case 4U: deps.irq_save = NULL; break;
        default: deps.irq_restore = NULL; break;
        }
        TEST_ASSERT_FALSE(app_init(&app, &deps));
        app_poll(&app); /* must be harmless */
        CHECK_SILENT();
    }
    TEST_ASSERT_FALSE(app_init(NULL, &DEPS));
    TEST_ASSERT_FALSE(app_init(&app, NULL));
}

/* Errors counted before app_init() are history, not new loss. */
static void test_earlier_uart_errors_are_not_new_loss(void)
{
    interrupt(SR_RXNE | SR_FE, 0U);
    TEST_ASSERT_TRUE(app_init(&app, &DEPS));
    EXCHANGE(PING, PING_OK);
}

/* ----- Commands ----- */

static void test_every_command(void)
{
    static const uint8_t status_head[] = {0xAA, 0x55, 0x0B, 0x84, 0x00, 0x1E, 0x96};

    EXCHANGE(PING, PING_OK);
    EXCHANGE(SET_90, SET_OK);
    TEST_ASSERT_EQUAL_UINT(1U, servo_calls);
    TEST_ASSERT_EQUAL_UINT8(90U, servo_argument);
    EXCHANGE(GET_ANGLE, ANGLE_90);
    EXCHANGE(LIMITS_30_150, LIMITS_OK);
    RECEIVE(GET_STATUS);
    app_poll(&app);
    TEST_ASSERT_EQUAL_UINT(17U, tx_length);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(status_head, tx, sizeof status_head);
}

/* Exact GET_STATUS bytes with both counters non-zero. */
static void test_get_status_reports_both_counters(void)
{
    /* 2 bytes dropped; the UART error count is whatever has accumulated in this run. */
    uint8_t expected[17] = {0xAA, 0x55, 0x0B, 0x84, 0x00, 0x00, 0xB4, 0x02, 0x00, 0x00, 0x00};
    uint8_t filler[RING_BUFFER_SIZE + 1U] = {0};

    RECEIVE(filler);
    interrupt(SR_RXNE | SR_ORE, 0U);
    app_poll(&app);

    const uint32_t errors = uart_get_error_count();
    ProtocolPacket packet = {.length = 11U, .command_id = 0x84U};

    packet.payload[2] = 180U;
    packet.payload[3] = 2U;
    for (uint8_t i = 0U; i < 4U; i++) {
        packet.payload[7U + i] = (uint8_t)(errors >> (8U * i));
    }
    TEST_ASSERT_EQUAL_UINT(17U, protocol_serialize(&packet, expected, sizeof expected));

    EXCHANGE(GET_STATUS, expected);
}

static void test_invalid_crc_is_silent(void)
{
    uint8_t frame[sizeof SET_90];

    memcpy(frame, SET_90, sizeof frame);
    frame[sizeof frame - 1U] ^= 1U;
    RECEIVE(frame);
    app_poll(&app);

    CHECK_SILENT();
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    EXCHANGE(PING, PING_OK);
}

static void test_rejected_commands_never_move_the_servo(void)
{
    EXCHANGE(SET_200, SET_OOR);
    EXCHANGE(SET_BAD_LENGTH, BAD_LENGTH_REPLY);
    EXCHANGE(UNKNOWN, UNKNOWN_REPLY);
    RECEIVE(SET_OK); /* an incoming response is ignored */
    app_poll(&app);

    CHECK_SILENT();
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
}

static void test_requests_queued_together_are_all_answered(void)
{
    uint8_t expected[sizeof SET_OK + sizeof ANGLE_90];

    memcpy(expected, SET_OK, sizeof SET_OK);
    memcpy(&expected[sizeof SET_OK], ANGLE_90, sizeof ANGLE_90);
    RECEIVE(SET_90);
    RECEIVE(GET_ANGLE);
    app_poll(&app);

    CHECK_TX(expected);
}

/* ----- Loss and recovery ----- */

static void check_recovered(void)
{
    CHECK_SILENT();
    EXCHANGE(PING, PING_OK);
}

static void test_uart_error_discards_pending_bytes(void)
{
    RECEIVE(SET_90); /* complete and not yet processed */
    interrupt(SR_RXNE | SR_FE, 0U);
    app_poll(&app);

    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_recovered();
}

static void test_overflow_discards_and_keeps_counters(void)
{
    uint8_t filler[RING_BUFFER_SIZE] = {0};

    RECEIVE(SET_90);
    RECEIVE(filler); /* overflows */
    app_poll(&app);

    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&app.rx));
    TEST_ASSERT_EQUAL_UINT32(8U, ring_buffer_get_dropped(&app.rx));
    check_recovered();
    TEST_ASSERT_EQUAL_UINT32(8U, ring_buffer_get_dropped(&app.rx));
}

/* Without the reset, the PING after the error would be eaten as payload. */
static void test_loss_during_a_partial_frame_resets_the_parser(void)
{
    static const uint8_t long_start[] = {0xAA, 0x55, 0x20, 0x01};

    RECEIVE(long_start);
    app_poll(&app);
    interrupt(SR_RXNE | SR_ORE, 0U);
    app_poll(&app);

    check_recovered();
}

static void inject_error(void) { interrupt(SR_RXNE | SR_ORE, 0U); }

/* The error arrives after the last byte was popped, before the acceptance check. */
static void test_loss_before_dispatch_drops_the_packet(void)
{
    RECEIVE(SET_90);
    interrupt_before_mask = inject_error;
    app_poll(&app);

    TEST_ASSERT_NULL_MESSAGE(interrupt_before_mask, "injection point not reached");
    TEST_ASSERT_EQUAL_UINT(0U, servo_calls);
    check_recovered();
}

/* After the acceptance point the packet stands; what follows is discarded. */
static void test_loss_during_transmit_keeps_the_answered_packet(void)
{
    RECEIVE(SET_90);
    RECEIVE(GET_ANGLE);
    during_transmit = inject_error;
    app_poll(&app);

    CHECK_TX(SET_OK);
    TEST_ASSERT_EQUAL_UINT(1U, servo_calls);
    check_recovered();
}

static void receive_ping(void) { RECEIVE(PING); }

static void test_bytes_received_while_transmitting_are_processed(void)
{
    uint8_t expected[sizeof SET_OK + sizeof PING_OK];

    memcpy(expected, SET_OK, sizeof SET_OK);
    memcpy(&expected[sizeof SET_OK], PING_OK, sizeof PING_OK);
    RECEIVE(SET_90);
    during_transmit = receive_ping;
    app_poll(&app);

    CHECK_TX(expected);
}

static void test_primask_is_restored_not_cleared(void)
{
    RECEIVE(PING);
    primask = 1U;
    app_poll(&app);

    TEST_ASSERT_EQUAL_UINT32(1U, primask);
}

/* ----- Timing ----- */

static void test_delayed_processing_uses_reception_times(void)
{
    receive_at(SET_90, 3U, 1000U);
    receive_at(&SET_90[3], sizeof SET_90 - 3U, 1019U);
    poll_at(5000U);

    CHECK_TX(SET_OK);
}

static void test_gap_between_reception_times_drops_the_frame(void)
{
    receive_at(SET_90, 3U, 1000U);
    receive_at(&SET_90[3], sizeof SET_90 - 3U, 1020U);
    poll_at(1020U); /* processing is prompt, the bytes were not */

    CHECK_SILENT();
}

static void test_idle_timeout_drops_a_partial_frame(void)
{
    receive_at(SET_90, 3U, 1000U);
    poll_at(1019U);
    receive_at(&SET_90[3], sizeof SET_90 - 3U, 1019U);
    poll_at(1019U);
    CHECK_TX(SET_OK);

    receive_at(SET_90, 3U, 2000U);
    poll_at(2020U);
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, app.parser.state);
    CHECK_SILENT();
}

static void rest_of_frame_arrives(void) { receive_at(&SET_90[3], sizeof SET_90 - 3U, 1019U); }

/* A byte that slips in before the idle snapshot must not be timed out. */
static void test_byte_arriving_before_the_idle_snapshot_is_kept(void)
{
    receive_at(SET_90, 3U, 1000U);
    poll_at(1000U);

    /* With nothing pending, save 1 is the loss check and save 2 the snapshot. */
    skip_empty_saves = 1U;
    interrupt_before_mask = rest_of_frame_arrives;
    poll_at(1500U);
    TEST_ASSERT_NULL_MESSAGE(interrupt_before_mask, "injection point not reached");
    poll_at(1500U);

    CHECK_TX(SET_OK);
}

static void test_timeout_across_counter_rollover(void)
{
    receive_at(SET_90, 3U, 0xFFFFFFF0U);
    poll_at(0xFFFFFFFFU);
    poll_at(0x00000003U); /* 19 ms after the last byte */
    receive_at(&SET_90[3], sizeof SET_90 - 3U, 0x00000003U);
    poll_at(0x00000003U);
    CHECK_TX(SET_OK);

    receive_at(SET_90, 3U, 0xFFFFFFF0U);
    poll_at(0x00000004U); /* 20 ms */
    TEST_ASSERT_EQUAL_INT(PARSER_WAIT_AA, app.parser.state);
    CHECK_SILENT();
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_startup_is_silent_and_reports_135);
    RUN_TEST(test_init_rejects_missing_dependencies);
    RUN_TEST(test_earlier_uart_errors_are_not_new_loss);
    RUN_TEST(test_every_command);
    RUN_TEST(test_get_status_reports_both_counters);
    RUN_TEST(test_invalid_crc_is_silent);
    RUN_TEST(test_rejected_commands_never_move_the_servo);
    RUN_TEST(test_requests_queued_together_are_all_answered);
    RUN_TEST(test_uart_error_discards_pending_bytes);
    RUN_TEST(test_overflow_discards_and_keeps_counters);
    RUN_TEST(test_loss_during_a_partial_frame_resets_the_parser);
    RUN_TEST(test_loss_before_dispatch_drops_the_packet);
    RUN_TEST(test_loss_during_transmit_keeps_the_answered_packet);
    RUN_TEST(test_bytes_received_while_transmitting_are_processed);
    RUN_TEST(test_primask_is_restored_not_cleared);
    RUN_TEST(test_delayed_processing_uses_reception_times);
    RUN_TEST(test_gap_between_reception_times_drops_the_frame);
    RUN_TEST(test_idle_timeout_drops_a_partial_frame);
    RUN_TEST(test_byte_arriving_before_the_idle_snapshot_is_kept);
    RUN_TEST(test_timeout_across_counter_rollover);
    return UNITY_END();
}
