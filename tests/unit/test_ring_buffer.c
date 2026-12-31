#include "lib/ring_buffer.h"
#include "unity.h"
#include <string.h>
static RingBuffer rb;
static uint32_t ts; /* timestamp output of pops that do not check it */


// Work before every test.
void setUp(void) { ring_buffer_init(&rb); }


// Work after every test.
void tearDown(void) {}

/* Infrastructure smoke test only: proves Unity builds, links and runs
 * against the project's real ring_buffer.h. Real tests go below.
 */

static void test_smoke_infrastructure_works(void) { TEST_ASSERT_TRUE(RING_BUFFER_SIZE > 1U); }

static void test_ring_buffer_init(void)
{
    TEST_ASSERT_EQUAL_UINT32(0U, rb.head);

    TEST_ASSERT_EQUAL_UINT32(0U, rb.tail);
    
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));

    TEST_ASSERT_FALSE(ring_buffer_is_full(&rb));

}


/* Usable capacity: one slot is kept free to tell full from empty. */
#define CAPACITY (RING_BUFFER_SIZE - 1U)

/* Timestamp stored with byte i of a sequence; distinct per slot and per sequence. */
#define STAMP(start, i) (0x10000U * (uint32_t)(start) + (uint32_t)(i))

/* Fill with CAPACITY bytes, value = (start + i) & 0xFF. Returns pushes that succeeded. */
static uint32_t fill_sequence(uint8_t start)
{
    uint32_t ok = 0U;
    for (uint32_t i = 0U; i < CAPACITY; i++) {
        if (ring_buffer_push(&rb, (uint8_t)(start + i), STAMP(start, i))) {
            ok++;
        }
    }
    return ok;
}

/* Drain everything, checking the same sequence comes out. Returns mismatches (+ missing pops). */
static uint32_t drain_and_count_errors(uint8_t start)
{
    uint32_t errors = 0U;
    uint8_t out = 0U;
    for (uint32_t i = 0U; i < CAPACITY; i++) {
        uint32_t stamp = 0U;
        if (!ring_buffer_pop(&rb, &out, &stamp) || out != (uint8_t)(start + i) ||
            stamp != STAMP(start, i)) {
            errors++;
        }
    }
    return errors;
}

static void test_push_then_pop_single_byte(void)
{
    uint8_t out = 0U;

    TEST_ASSERT_TRUE(ring_buffer_push(&rb, 0x5AU, 0U));
    TEST_ASSERT_FALSE(ring_buffer_is_empty(&rb));
    TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_HEX8(0x5AU, out);
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
}

static void test_push_63_bytes_succeeds(void)
{
    TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(1U));
    TEST_ASSERT_TRUE(ring_buffer_is_full(&rb));
    TEST_ASSERT_FALSE(ring_buffer_is_empty(&rb));
}

static void test_push_64th_byte_rejected_when_full(void)
{
    (void)fill_sequence(1U);

    TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));
}

static void test_pop_from_empty_fails_and_leaves_output(void)
{
    uint8_t out = 0xA5U;

    TEST_ASSERT_FALSE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_HEX8(0xA5U, out);
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
}

static void test_fifo_order_preserved(void)
{
    uint8_t out = 0U;
    const uint8_t in[] = {10U, 20U, 30U, 40U, 50U};

    for (uint32_t i = 0U; i < sizeof(in); i++) {
        TEST_ASSERT_TRUE(ring_buffer_push(&rb, in[i], 0U));
    }
    for (uint32_t i = 0U; i < sizeof(in); i++) {
        TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
        TEST_ASSERT_EQUAL_UINT8(in[i], out);
    }
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
}

static void test_wraparound_of_head_and_tail(void)
{
    uint8_t out = 0U;

    /* Advance both indices to 60. */
    for (uint32_t i = 0U; i < 60U; i++) {
        TEST_ASSERT_TRUE(ring_buffer_push(&rb, (uint8_t)i, 0U));
        TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
    }
    TEST_ASSERT_EQUAL_UINT32(60U, rb.head);
    TEST_ASSERT_EQUAL_UINT32(60U, rb.tail);

    /* Push 10 bytes: head crosses 63 -> 0. */
    for (uint32_t i = 0U; i < 10U; i++) {
        TEST_ASSERT_TRUE(ring_buffer_push(&rb, (uint8_t)(100U + i), 0U));
    }
    TEST_ASSERT_EQUAL_UINT32(6U, rb.head);
    TEST_ASSERT_EQUAL_UINT32(60U, rb.tail);

    /* Pop 10 bytes: tail crosses 63 -> 0, order intact. */
    for (uint32_t i = 0U; i < 10U; i++) {
        TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
        TEST_ASSERT_EQUAL_UINT8((uint8_t)(100U + i), out);
    }
    TEST_ASSERT_EQUAL_UINT32(6U, rb.head);
    TEST_ASSERT_EQUAL_UINT32(6U, rb.tail);
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
}

static void test_failed_push_preserves_contents_and_indices(void)
{
    (void)fill_sequence(1U);
    uint8_t snapshot[RING_BUFFER_SIZE];
    memcpy(snapshot, rb.data, sizeof(snapshot));
    uint32_t head = rb.head;
    uint32_t tail = rb.tail;

    TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));

    TEST_ASSERT_EQUAL_UINT32(head, rb.head);
    TEST_ASSERT_EQUAL_UINT32(tail, rb.tail);
    TEST_ASSERT_EQUAL_UINT8_ARRAY(snapshot, rb.data, RING_BUFFER_SIZE);
    TEST_ASSERT_EQUAL_UINT32(0U, drain_and_count_errors(1U));
}

static void test_failed_pop_preserves_contents_and_indices(void)
{
    uint8_t out = 0x77U;
    uint8_t snapshot[RING_BUFFER_SIZE];
    memcpy(snapshot, rb.data, sizeof(snapshot));

    TEST_ASSERT_FALSE(ring_buffer_pop(&rb, &out, &ts));

    TEST_ASSERT_EQUAL_UINT32(0U, rb.head);
    TEST_ASSERT_EQUAL_UINT32(0U, rb.tail);
    TEST_ASSERT_EQUAL_UINT8_ARRAY(snapshot, rb.data, RING_BUFFER_SIZE);
}

static void test_data_values_0x00_and_0xFF(void)
{
    uint8_t out = 0x55U;

    TEST_ASSERT_TRUE(ring_buffer_push(&rb, 0x00U, 0U));
    TEST_ASSERT_TRUE(ring_buffer_push(&rb, 0xFFU, 0U));
    TEST_ASSERT_TRUE(ring_buffer_push(&rb, 0x00U, 0U));

    TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_HEX8(0x00U, out);
    TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_HEX8(0xFFU, out);
    TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_HEX8(0x00U, out);
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
}

static void test_multiple_fill_and_drain_cycles(void)
{
    for (uint32_t cycle = 0U; cycle < 5U; cycle++) {
        uint8_t start = (uint8_t)(cycle * 37U);
        uint8_t out = 0U;

        TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(start));
        TEST_ASSERT_TRUE(ring_buffer_is_full(&rb));
        TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));
        TEST_ASSERT_EQUAL_UINT32(0U, drain_and_count_errors(start));
        TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
        TEST_ASSERT_FALSE(ring_buffer_pop(&rb, &out, &ts));
    }
}

/* --- dropped_bytes counter, observed only through ring_buffer_get_dropped() --- */

static void test_dropped_is_zero_after_init_of_dirty_memory(void)
{
    /* A static RingBuffer starts zeroed, which would hide a missing init. */
    RingBuffer dirty;
    memset(&dirty, 0xFF, sizeof(dirty));

    ring_buffer_init(&dirty);

    TEST_ASSERT_EQUAL_UINT32(0U, ring_buffer_get_dropped(&dirty));
}

static void test_successful_operations_do_not_change_dropped(void)
{
    uint8_t out = 0U;

    /* Includes filling to capacity and wrapping around. */
    for (uint32_t cycle = 0U; cycle < 3U; cycle++) {
        for (uint32_t i = 0U; i < CAPACITY; i++) {
            TEST_ASSERT_TRUE(ring_buffer_push(&rb, (uint8_t)i, 0U));
            TEST_ASSERT_EQUAL_UINT32(0U, ring_buffer_get_dropped(&rb));
        }
        for (uint32_t i = 0U; i < CAPACITY; i++) {
            TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
            TEST_ASSERT_EQUAL_UINT32(0U, ring_buffer_get_dropped(&rb));
        }
    }
}

static void test_failed_pop_does_not_change_dropped(void)
{
    uint8_t out = 0U;

    TEST_ASSERT_FALSE(ring_buffer_pop(&rb, &out, &ts));

    TEST_ASSERT_EQUAL_UINT32(0U, ring_buffer_get_dropped(&rb));
}

static void test_each_push_to_full_buffer_adds_exactly_one(void)
{
    TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(1U));

    for (uint32_t attempt = 1U; attempt <= 200U; attempt++) {
        TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));
        TEST_ASSERT_EQUAL_UINT32(attempt, ring_buffer_get_dropped(&rb));
    }
}

static void test_dropped_pushes_do_not_overwrite_data(void)
{
    /* Move the indices first so the full buffer straddles the wrap point. */
    uint8_t out = 0U;
    for (uint32_t i = 0U; i < 40U; i++) {
        TEST_ASSERT_TRUE(ring_buffer_push(&rb, 0x11U, 0U));
        TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
    }
    TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(1U));

    for (uint32_t i = 0U; i < 10U; i++) {
        TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));
    }

    TEST_ASSERT_EQUAL_UINT32(10U, ring_buffer_get_dropped(&rb));
    TEST_ASSERT_EQUAL_UINT32(0U, drain_and_count_errors(1U));
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
}

static void test_normal_operation_resumes_after_space_is_freed(void)
{
    uint8_t out = 0U;
    TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(1U));
    TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));

    TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_UINT8(1U, out);
    TEST_ASSERT_TRUE(ring_buffer_push(&rb, (uint8_t)(1U + CAPACITY), STAMP(2U, CAPACITY - 1U)));
    TEST_ASSERT_EQUAL_UINT32(1U, ring_buffer_get_dropped(&rb));

    /* Full again: the count continues from where it was. */
    TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));
    TEST_ASSERT_EQUAL_UINT32(2U, ring_buffer_get_dropped(&rb));

    for (uint32_t i = 1U; i <= CAPACITY; i++) {
        uint32_t stamp = 0U;
        TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &stamp));
        TEST_ASSERT_EQUAL_UINT8((uint8_t)(1U + i), out);
        TEST_ASSERT_EQUAL_UINT32((i < CAPACITY) ? STAMP(1U, i) : STAMP(2U, CAPACITY - 1U), stamp);
    }
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
    TEST_ASSERT_EQUAL_UINT32(2U, ring_buffer_get_dropped(&rb));
}

static void test_reinit_without_concurrent_use_resets_dropped_and_queue(void)
{
    /* Single-threaded: no producer or consumer is active during init. */
    uint8_t out = 0U;
    TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(1U));
    TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));
    TEST_ASSERT_EQUAL_UINT32(1U, ring_buffer_get_dropped(&rb));

    ring_buffer_init(&rb);

    TEST_ASSERT_EQUAL_UINT32(0U, ring_buffer_get_dropped(&rb));
    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
    TEST_ASSERT_FALSE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(7U));
    TEST_ASSERT_EQUAL_UINT32(0U, ring_buffer_get_dropped(&rb));
    TEST_ASSERT_EQUAL_UINT32(0U, drain_and_count_errors(7U));
}

/* --- timestamps and consumer-side discard --- */

static void test_each_byte_keeps_its_own_timestamp(void)
{
    const uint32_t stamps[] = {0U, 1U, 0x7FFFFFFFU, 0xFFFFFFFFU, 3U};
    uint8_t out = 0U;
    uint32_t stamp = 0U;

    for (uint32_t i = 0U; i < 5U; i++) {
        TEST_ASSERT_TRUE(ring_buffer_push(&rb, (uint8_t)i, stamps[i]));
    }
    for (uint32_t i = 0U; i < 5U; i++) {
        TEST_ASSERT_TRUE(ring_buffer_pop(&rb, &out, &stamp));
        TEST_ASSERT_EQUAL_UINT8((uint8_t)i, out);
        TEST_ASSERT_EQUAL_HEX32(stamps[i], stamp);
    }
}

static void test_failed_pop_and_push_leave_timestamps(void)
{
    uint8_t out = 0U;
    uint32_t stamp = 0x12345678U;
    uint32_t snapshot[RING_BUFFER_SIZE];

    TEST_ASSERT_FALSE(ring_buffer_pop(&rb, &out, &stamp));
    TEST_ASSERT_EQUAL_HEX32(0x12345678U, stamp);

    (void)fill_sequence(1U);
    memcpy(snapshot, rb.timestamp_ms, sizeof(snapshot));
    TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0xDEADBEEFU));
    TEST_ASSERT_EQUAL_HEX32_ARRAY(snapshot, rb.timestamp_ms, RING_BUFFER_SIZE);
}

static void test_discard_all_empties_and_keeps_counter(void)
{
    uint8_t out = 0U;
    (void)fill_sequence(1U);
    TEST_ASSERT_FALSE(ring_buffer_push(&rb, 0xEEU, 0U));
    const uint32_t head = rb.head;

    ring_buffer_discard_all(&rb);

    TEST_ASSERT_TRUE(ring_buffer_is_empty(&rb));
    TEST_ASSERT_EQUAL_UINT32(head, rb.head); /* producer index is not the consumer's */
    TEST_ASSERT_EQUAL_UINT32(1U, ring_buffer_get_dropped(&rb));
    TEST_ASSERT_FALSE(ring_buffer_pop(&rb, &out, &ts));
    TEST_ASSERT_EQUAL_UINT32(CAPACITY, fill_sequence(7U));
    TEST_ASSERT_EQUAL_UINT32(0U, drain_and_count_errors(7U));
}

int main(void) {
    UNITY_BEGIN();

    RUN_TEST(test_smoke_infrastructure_works);
    RUN_TEST(test_ring_buffer_init);
    RUN_TEST(test_push_then_pop_single_byte);
    RUN_TEST(test_push_63_bytes_succeeds);
    RUN_TEST(test_push_64th_byte_rejected_when_full);
    RUN_TEST(test_pop_from_empty_fails_and_leaves_output);
    RUN_TEST(test_fifo_order_preserved);
    RUN_TEST(test_wraparound_of_head_and_tail);
    RUN_TEST(test_failed_push_preserves_contents_and_indices);
    RUN_TEST(test_failed_pop_preserves_contents_and_indices);
    RUN_TEST(test_data_values_0x00_and_0xFF);
    RUN_TEST(test_multiple_fill_and_drain_cycles);
    RUN_TEST(test_dropped_is_zero_after_init_of_dirty_memory);
    RUN_TEST(test_successful_operations_do_not_change_dropped);
    RUN_TEST(test_failed_pop_does_not_change_dropped);
    RUN_TEST(test_each_push_to_full_buffer_adds_exactly_one);
    RUN_TEST(test_dropped_pushes_do_not_overwrite_data);
    RUN_TEST(test_normal_operation_resumes_after_space_is_freed);
    RUN_TEST(test_reinit_without_concurrent_use_resets_dropped_and_queue);
    RUN_TEST(test_each_byte_keeps_its_own_timestamp);
    RUN_TEST(test_failed_pop_and_push_leave_timestamps);
    RUN_TEST(test_discard_all_empties_and_keeps_counter);

    return UNITY_END();
}
