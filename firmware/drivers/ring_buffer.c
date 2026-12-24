#include "ring_buffer.h"

void ring_buffer_init(RingBuffer *rb) {
    rb->head = 0U;
    rb->tail = 0U;
}

bool ring_buffer_is_empty(const RingBuffer *rb) { return rb->head == rb->tail; }

bool ring_buffer_is_full(const RingBuffer *rb) {
    uint32_t next_head = (rb->head + 1U) % RING_BUFFER_SIZE;

    return next_head == rb->tail;
}

bool ring_buffer_push(RingBuffer *rb, uint8_t data) {
    if (ring_buffer_is_full(rb)) {
        return false;
    }
    rb->data[rb->head] = data;
    if (rb->head == RING_BUFFER_SIZE - 1) {
        rb->head = 0;
    } else {
        rb->head++;
    }
    return true;
}

bool ring_buffer_pop(RingBuffer *rb, uint8_t *data) {
    if (ring_buffer_is_empty(rb))
        return false;

    *data = rb->data[rb->tail];
    rb->tail = (rb->tail + 1U) % RING_BUFFER_SIZE;
    return true;
}
