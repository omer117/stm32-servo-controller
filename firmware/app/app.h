#ifndef APP_H
#define APP_H

#include "protocol/dispatcher.h"
#include "protocol/parser.h"
#include "protocol/protocol.h"
#include "lib/ring_buffer.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/*
 * Hardware-independent application layer, run from the main loop:
 *
 *   rx ring buffer -> parser -> dispatcher -> serializer -> transmit
 *
 * The UART ISR fills context->rx. All hardware access is injected.
 *
 * Data loss: the dropped-byte counter of the ring buffer and the UART error
 * counter are compared with the values last seen. If either changed, all
 * pending bytes are discarded and the parser is reset. The counters are not
 * cleared.
 *
 * Acceptance point: a completed packet is accepted if the counters are still
 * unchanged at the check that follows its last byte. From there it is
 * dispatched and answered even if loss occurs afterwards. Otherwise it is
 * dropped with no response, and the host recovers by its timeout.
 */

typedef struct {
    void (*set_angle)(uint8_t angle);
    uint32_t (*millis)(void); /* same time base as the RX timestamps */
    uint32_t (*uart_errors)(void);
    /* May block. Receive interrupts must stay enabled while it runs. */
    void (*transmit)(const uint8_t *data, size_t length);
    uint32_t (*irq_save)(void); /* mask interrupts, return the previous state */
    void (*irq_restore)(uint32_t state);
} AppDependencies;

/* Allocate statically. rx is written by the ISR; do not touch the other fields. */
typedef struct {
    RingBuffer rx;
    PacketParser parser;
    DispatcherContext dispatcher;
    AppDependencies deps;
    ProtocolPacket request;
    ProtocolPacket response;
    uint8_t tx[PROTOCOL_MAX_FRAME];
    uint32_t seen_dropped;
    uint32_t seen_uart_errors;
} AppContext;

/*
 * Initialize everything, including context->rx. Call before the RX interrupt is
 * enabled, and only once while it is. Nothing is transmitted and the servo is
 * not commanded. Returns false if an argument or a dependency is missing; the
 * context must then not be polled.
 */
bool app_init(AppContext *context, const AppDependencies *deps);

/*
 * Process all pending bytes, answer the completed requests, then apply the
 * inter-byte timeout if no byte is pending. Call continuously from one context.
 */
void app_poll(AppContext *context);

#endif /* APP_H */
