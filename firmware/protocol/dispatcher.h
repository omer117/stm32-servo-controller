#ifndef DISPATCHER_H
#define DISPATCHER_H

#include "protocol/protocol.h"

#include <stdbool.h>
#include <stdint.h>

/*
 * Hardware-independent command dispatcher: turns one validated request packet
 * into application state changes and a response packet. It accesses no
 * peripheral; the servo and the diagnostic counters are injected.
 *
 * Ownership: the caller owns the DispatcherContext and both packets. The
 * dispatcher keeps no pointer to a packet and has no global state, so contexts
 * are independent. Not reentrant: use one context from one execution context.
 */

#define DISPATCHER_ANGLE_LIMIT   180U /* highest angle the protocol accepts */
#define DISPATCHER_INITIAL_ANGLE 135U

/* Both counters wrap as uint32_t. */
typedef struct {
    uint32_t dropped_bytes;
    uint32_t uart_errors;
} DiagnosticCounters;

typedef struct {
    /* Command the servo. Called only with an accepted angle. Required. */
    void (*set_angle)(uint8_t angle);
    /* Fill both fields of *counters. Required. */
    void (*read_diagnostics)(void *user, DiagnosticCounters *counters);
    /* Passed unchanged to read_diagnostics; may be NULL. */
    void *diagnostics_user;
} DispatcherDependencies;

/*
 * Read-only for callers. Between calls:
 * 0 <= min_angle <= current_angle <= max_angle <= DISPATCHER_ANGLE_LIMIT.
 * current_angle is the last requested angle, not a measured position.
 */
typedef struct {
    uint8_t current_angle;
    uint8_t min_angle;
    uint8_t max_angle;
    DispatcherDependencies deps; /* copied by dispatcher_init() */
} DispatcherContext;

typedef enum {
    DISPATCH_RESPONSE = 0, /* *response holds a reply, possibly an error status */
    DISPATCH_IGNORED,      /* incoming response ID: send nothing */
    DISPATCH_ERROR         /* caller error or missing dependency: nothing was done */
} DispatchResult;

/*
 * Set the initial logical state (135 degrees, limits 0..180) and copy *deps.
 * The servo is NOT commanded: the caller must put it at
 * DISPATCHER_INITIAL_ANGLE itself.
 *
 * Returns false if context or deps is NULL or a required callback is missing;
 * a non-NULL context then answers every request with DISPATCH_ERROR.
 * A context must be initialized before any other use.
 */
bool dispatcher_init(DispatcherContext *context, const DispatcherDependencies *deps);

/*
 * Handle one request. request and response must be different objects.
 * *response is written only when DISPATCH_RESPONSE is returned.
 */
DispatchResult dispatcher_handle(DispatcherContext *context, const ProtocolPacket *request,
                                 ProtocolPacket *response);

#endif /* DISPATCHER_H */
