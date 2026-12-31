#include "protocol/dispatcher.h"

#include <stddef.h>

/*
 * A handler gets a payload whose length the table has already checked. The
 * response arrives holding only the status byte; a handler that succeeds with
 * data writes it from payload[1] and raises response->length. A handler that
 * returns an error must not change the context or the response.
 */
typedef ProtocolStatus (*CommandHandler)(DispatcherContext *context, const uint8_t *payload,
                                         ProtocolPacket *response);

typedef struct {
    uint8_t command_id;
    uint8_t request_length;
    CommandHandler handler;
} CommandEntry;

static void append_u8(ProtocolPacket *response, uint8_t value)
{
    response->payload[response->length] = value;
    response->length++;
}

/* Wire order is little endian whatever the host is. */
static void append_u32_le(ProtocolPacket *response, uint32_t value)
{
    for (uint8_t shift = 0U; shift < 32U; shift += 8U) {
        append_u8(response, (uint8_t)(value >> shift));
    }
}

static ProtocolStatus handle_set_angle(DispatcherContext *context, const uint8_t *payload,
                                       ProtocolPacket *response)
{
    const uint8_t angle = payload[0];

    (void)response;
    if (angle > DISPATCHER_ANGLE_LIMIT || angle < context->min_angle ||
        angle > context->max_angle) {
        return STATUS_OUT_OF_RANGE;
    }

    context->deps.set_angle(angle);
    context->current_angle = angle;
    return STATUS_OK;
}

static ProtocolStatus handle_get_angle(DispatcherContext *context, const uint8_t *payload,
                                       ProtocolPacket *response)
{
    (void)payload;
    append_u8(response, context->current_angle);
    return STATUS_OK;
}

static ProtocolStatus handle_ping(DispatcherContext *context, const uint8_t *payload,
                                  ProtocolPacket *response)
{
    (void)context;
    (void)payload;
    (void)response;
    return STATUS_OK;
}

static ProtocolStatus handle_get_status(DispatcherContext *context, const uint8_t *payload,
                                        ProtocolPacket *response)
{
    DiagnosticCounters counters;

    (void)payload;
    /* Set first: an initializer could become a memset call, and there is no libc. */
    counters.dropped_bytes = 0U;
    counters.uart_errors = 0U;
    context->deps.read_diagnostics(context->deps.diagnostics_user, &counters);

    append_u8(response, context->min_angle);
    append_u8(response, context->max_angle);
    append_u32_le(response, counters.dropped_bytes);
    append_u32_le(response, counters.uart_errors);
    return STATUS_OK;
}

static ProtocolStatus handle_set_limits(DispatcherContext *context, const uint8_t *payload,
                                        ProtocolPacket *response)
{
    const uint8_t min = payload[0];
    const uint8_t max = payload[1];

    (void)response;
    /* Validate everything, then commit. Values are judged before state. */
    if (min > max || max > DISPATCHER_ANGLE_LIMIT) { /* min <= max bounds min too */
        return STATUS_OUT_OF_RANGE;
    }
    if (context->current_angle < min || context->current_angle > max) {
        return STATUS_INVALID_STATE;
    }

    context->min_angle = min;
    context->max_angle = max;
    return STATUS_OK;
}

static const CommandEntry COMMANDS[] = {
    {CMD_SET_ANGLE, 1U, handle_set_angle},
    {CMD_GET_ANGLE, 0U, handle_get_angle},
    {CMD_PING, 0U, handle_ping},
    {CMD_GET_STATUS, 0U, handle_get_status},
    {CMD_SET_LIMITS, 2U, handle_set_limits},
};

static const CommandEntry *find_command(uint8_t command_id)
{
    for (size_t i = 0U; i < sizeof COMMANDS / sizeof COMMANDS[0]; i++) {
        if (COMMANDS[i].command_id == command_id) {
            return &COMMANDS[i];
        }
    }
    return NULL;
}

bool dispatcher_init(DispatcherContext *context, const DispatcherDependencies *deps)
{
    if (context == NULL) {
        return false;
    }

    context->current_angle = DISPATCHER_INITIAL_ANGLE;
    context->min_angle = 0U;
    context->max_angle = DISPATCHER_ANGLE_LIMIT;
    context->deps.set_angle = NULL;
    context->deps.read_diagnostics = NULL;
    context->deps.diagnostics_user = NULL;

    if (deps == NULL || deps->set_angle == NULL || deps->read_diagnostics == NULL) {
        return false;
    }

    /* Field by field: a struct copy may become a memcpy call. */
    context->deps.set_angle = deps->set_angle;
    context->deps.read_diagnostics = deps->read_diagnostics;
    context->deps.diagnostics_user = deps->diagnostics_user;
    return true;
}

DispatchResult dispatcher_handle(DispatcherContext *context, const ProtocolPacket *request,
                                 ProtocolPacket *response)
{
    if (context == NULL || request == NULL || response == NULL || request == response ||
        context->deps.set_angle == NULL || context->deps.read_diagnostics == NULL) {
        return DISPATCH_ERROR;
    }

    if ((request->command_id & PROTOCOL_RESPONSE_BIT) != 0U) {
        return DISPATCH_IGNORED;
    }

    response->command_id = (uint8_t)(request->command_id | PROTOCOL_RESPONSE_BIT);
    response->length = 1U; /* the status byte */
    for (uint8_t i = 0U; i < PROTOCOL_MAX_PAYLOAD; i++) {
        response->payload[i] = 0U;
    }

    const CommandEntry *command = find_command(request->command_id);
    ProtocolStatus status;

    if (command == NULL) {
        status = STATUS_UNKNOWN_CMD;
    } else if (request->length != command->request_length) {
        status = STATUS_INVALID_LENGTH;
    } else {
        status = command->handler(context, request->payload, response);
    }

    response->payload[0] = (uint8_t)status;
    return DISPATCH_RESPONSE;
}
