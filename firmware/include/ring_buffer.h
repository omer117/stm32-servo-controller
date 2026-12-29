#ifndef RING_BUFFER_H
#define RING_BUFFER_H

#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>

#define RING_BUFFER_SIZE 64U

typedef struct {
    uint8_t data[RING_BUFFER_SIZE];

    _Atomic(uint32_t) head;
    _Atomic(uint32_t) tail;
    _Atomic(uint32_t) dropped_bytes;
} RingBuffer;

uint32_t ring_buffer_get_dropped(const RingBuffer *rb);

void ring_buffer_init(RingBuffer *rb);

bool ring_buffer_is_empty(const RingBuffer *rb);

bool ring_buffer_is_full(const RingBuffer *rb);

bool ring_buffer_push(RingBuffer *rb, uint8_t data);

bool ring_buffer_pop(RingBuffer *rb, uint8_t *data);

#endif