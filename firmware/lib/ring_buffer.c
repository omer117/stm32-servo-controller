#include "lib/ring_buffer.h"

void ring_buffer_init(RingBuffer *rb) {
    atomic_init(&rb->dropped_bytes, 0U);
    atomic_init(&rb->head, 0U);
    atomic_init(&rb->tail, 0U);
}

bool ring_buffer_is_empty(const RingBuffer *rb) { return rb->head == rb->tail; }

bool ring_buffer_is_full(const RingBuffer *rb) {
    uint32_t next_head = (rb->head + 1U) % RING_BUFFER_SIZE;

    return next_head == rb->tail;
}

void ring_buffer_discard_all(RingBuffer *rb) {
    uint32_t head = atomic_load_explicit(&rb->head, memory_order_acquire);

    atomic_store_explicit(&rb->tail, head, memory_order_release);
}

bool ring_buffer_push(RingBuffer *rb, uint8_t data, uint32_t timestamp_ms) {
    uint32_t head = atomic_load_explicit(&rb->head, memory_order_relaxed);
    uint32_t tail = atomic_load_explicit(&rb->tail, memory_order_acquire);
    uint32_t next = (head + 1U) % RING_BUFFER_SIZE;

    if (next == tail) {
        uint32_t dropped = atomic_load_explicit(&rb->dropped_bytes, memory_order_relaxed);

        atomic_store_explicit(&rb->dropped_bytes, dropped + 1U, memory_order_relaxed);

        return false;
    }


    rb->data[head] = data;
    rb->timestamp_ms[head] = timestamp_ms;
    atomic_store_explicit(&rb->head, next, memory_order_release);
    return true;
}

bool ring_buffer_pop(RingBuffer *rb, uint8_t *data, uint32_t *timestamp_ms) {
    uint32_t tail = atomic_load_explicit(&rb->tail, memory_order_relaxed);
    uint32_t head = atomic_load_explicit(&rb->head, memory_order_acquire);

    if (head == tail) {
        return false;
    }

    *data = rb->data[tail];
    *timestamp_ms = rb->timestamp_ms[tail];
    uint32_t next = (tail + 1U) % RING_BUFFER_SIZE;
    atomic_store_explicit(&rb->tail, next, memory_order_release);
    return true;
}

uint32_t ring_buffer_get_dropped(const RingBuffer *rb) {
    return atomic_load_explicit(&rb->dropped_bytes, memory_order_relaxed);
}