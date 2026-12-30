#ifndef RING_BUFFER_H
#define RING_BUFFER_H

#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>

#define RING_BUFFER_SIZE 64U

/*
 * Single producer (USART2 ISR), single consumer (main loop). Only the producer
 * writes data[], timestamp_ms[], head and dropped_bytes; only the consumer
 * writes tail. The release store of head publishes the byte and its timestamp
 * together.
 *
 * Two parallel arrays instead of an array of {byte, timestamp} structs: the
 * struct would carry 3 padding bytes per slot.
 */
typedef struct {
    uint8_t data[RING_BUFFER_SIZE];
    uint32_t timestamp_ms[RING_BUFFER_SIZE]; /* reception time of data[i] */

    _Atomic(uint32_t) head;
    _Atomic(uint32_t) tail;
    _Atomic(uint32_t) dropped_bytes;
} RingBuffer;

uint32_t ring_buffer_get_dropped(const RingBuffer *rb);

void ring_buffer_init(RingBuffer *rb);

bool ring_buffer_is_empty(const RingBuffer *rb);

bool ring_buffer_is_full(const RingBuffer *rb);

bool ring_buffer_push(RingBuffer *rb, uint8_t data, uint32_t timestamp_ms);

/* On false neither output is written. */
bool ring_buffer_pop(RingBuffer *rb, uint8_t *data, uint32_t *timestamp_ms);

/*
 * Consumer side only: drop everything pushed so far by moving tail to head.
 * Safe while the producer is active. Counters are not changed.
 */
void ring_buffer_discard_all(RingBuffer *rb);

#endif