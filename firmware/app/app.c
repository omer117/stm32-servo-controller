#include "app/app.h"

static void read_diagnostics(void *user, DiagnosticCounters *counters) {
    const AppContext *context = (const AppContext *)user;

    counters->dropped_bytes = ring_buffer_get_dropped(&context->rx);
    counters->uart_errors = context->deps.uart_errors();
}

bool app_init(AppContext *context, const AppDependencies *deps) {
    if (context == NULL) {
        return false;
    }

    ring_buffer_init(&context->rx);
    parser_init(&context->parser, PARSER_DEFAULT_TIMEOUT_MS);
    context->deps.transmit = NULL; // marks the context as not usable

    if (deps == NULL || deps->set_angle == NULL || deps->millis == NULL ||
        deps->uart_errors == NULL || deps->transmit == NULL || deps->irq_save == NULL ||
        deps->irq_restore == NULL) {
        return false;
    }

    // Field by field: a struct copy may become a memcpy call, and there is no libc.
    context->deps.set_angle = deps->set_angle;
    context->deps.millis = deps->millis;
    context->deps.uart_errors = deps->uart_errors;
    context->deps.irq_save = deps->irq_save;
    context->deps.irq_restore = deps->irq_restore;
    context->deps.transmit = deps->transmit;

    context->seen_dropped = ring_buffer_get_dropped(&context->rx);
    context->seen_uart_errors = deps->uart_errors();

    DispatcherDependencies dispatcher_deps;
    dispatcher_deps.set_angle = deps->set_angle;
    dispatcher_deps.read_diagnostics = read_diagnostics;
    dispatcher_deps.diagnostics_user = context;
    return dispatcher_init(&context->dispatcher, &dispatcher_deps);
}

/*
 * If bytes were lost since the last call, discard everything pending and reset
 * the parser. Reading the counters and discarding happen with interrupts masked,
 * so no byte or error can fall between the two.
 */
static bool discard_if_lost(AppContext *context) {
    const uint32_t state = context->deps.irq_save();
    const uint32_t dropped = ring_buffer_get_dropped(&context->rx);
    const uint32_t errors = context->deps.uart_errors();
    const bool lost = dropped != context->seen_dropped || errors != context->seen_uart_errors;

    if (lost) {
        context->seen_dropped = dropped;
        context->seen_uart_errors = errors;
        ring_buffer_discard_all(&context->rx);
    }
    context->deps.irq_restore(state);

    if (lost) {
        parser_reset(&context->parser);
    }
    return lost;
}

static void answer_request(AppContext *context) {
    if (dispatcher_handle(&context->dispatcher, &context->request, &context->response) !=
        DISPATCH_RESPONSE) {
        return;
    }

    const size_t length = protocol_serialize(&context->response, context->tx, sizeof context->tx);

    if (length != 0U) {
        context->deps.transmit(context->tx, length);
    }
}

/*
 * Apply the inter-byte timeout while nothing is pending. "Empty" and "now" are
 * taken together with interrupts masked: a byte not seen here is received, and
 * time stamped, at or after now.
 */
static void check_idle_timeout(AppContext *context) {
    const uint32_t state = context->deps.irq_save();
    const bool idle = ring_buffer_is_empty(&context->rx);
    const uint32_t now_ms = context->deps.millis();
    context->deps.irq_restore(state);

    if (idle) {
        (void)parser_check_timeout(&context->parser, now_ms);
    }
}

void app_poll(AppContext *context) {
    uint8_t byte;
    uint32_t received_ms;

    if (context == NULL || context->deps.transmit == NULL) {
        return;
    }

    for (;;) {
        (void)discard_if_lost(context);

        if (!ring_buffer_pop(&context->rx, &byte, &received_ms)) {
            break;
        }

        // The second check is the acceptance point of a completed packet.
        if (parser_feed_byte(&context->parser, byte, received_ms, &context->request) &&
            !discard_if_lost(context)) {
            answer_request(context);
        }
    }

    check_idle_timeout(context);
}
