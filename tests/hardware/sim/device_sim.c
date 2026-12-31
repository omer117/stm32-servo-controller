/*
 * The firmware application, UART interrupt body, ring buffer and protocol core
 * running on the PC on a virtual clock. Driven by tools/hostproto/sim.py.
 *
 * Simulated: byte time on the wire (87 us), blocking transmission, the 1 ms
 * tick, masking of the UART interrupt (a second byte while one is pending gives
 * an overrun). Not simulated: CPU time, electrical errors, the PWM timer.
 *
 * Commands on stdin, one per line; each is answered by zero or more "T <hex>"
 * lines and one "OK <time_us> <angle> <servo_calls>".
 *   S <hex>   the host starts sending these bytes now
 *   W <us>    run for this long of virtual time
 *   M <0|1>   unmask or mask the UART interrupt
 */
#include "app/app.h"
#include "protocol/dispatcher.h"
#include "drivers/systick.h"
#include "drivers/uart.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BYTE_US   87U
#define SR_ORE    (1U << 3U)
#define SR_RXNE   (1U << 5U)
#define QUEUE_MAX 16384U

static AppContext app;
static USART_TypeDef usart;

static uint64_t now_us;
static uint64_t last_tick_us;

static struct {
    uint64_t at_us;
    uint8_t byte;
} queue[QUEUE_MAX];
static unsigned queue_head, queue_tail;
static uint64_t line_free_us;

static int masked, pending, overrun;
static uint8_t pending_byte;

static unsigned servo_calls;
static unsigned servo_angle = DISPATCHER_INITIAL_ANGLE;

static void set_angle(uint8_t angle) {
    servo_angle = angle;
    servo_calls++;
}

static void interrupt(uint32_t status, uint8_t byte) {
    usart.SR = status;
    usart.DR = byte;
    uart_rx_handle(&usart);
}

/* Advance the clock, delivering ticks and received bytes in time order. */
static void advance_to(uint64_t target_us) {
    for (;;) {
        uint64_t tick_us = last_tick_us + 1000U;
        int have_byte = queue_head != queue_tail && queue[queue_head].at_us <= target_us;

        if (tick_us <= target_us && (!have_byte || tick_us <= queue[queue_head].at_us)) {
            now_us = last_tick_us = tick_us;
            SysTick_Handler();
        } else if (have_byte) {
            uint8_t byte = queue[queue_head].byte;

            if (queue[queue_head].at_us > now_us) {
                now_us = queue[queue_head].at_us;
            }
            queue_head = (queue_head + 1U) % QUEUE_MAX;
            if (!masked) {
                interrupt(SR_RXNE, byte);
            } else if (pending) {
                overrun = 1; /* the earlier byte stays, this one is lost */
            } else {
                pending = 1;
                pending_byte = byte;
            }
        } else {
            break;
        }
    }
    now_us = target_us;
}

/* Blocking transmission: reception continues while each byte goes out. */
static void transmit(const uint8_t *data, size_t length) {
    printf("T ");
    for (size_t i = 0U; i < length; i++) {
        advance_to(now_us + BYTE_US);
        printf("%02X", data[i]);
    }
    printf("\n");
}

/* Interrupts are delivered only between calls into the application. */
static uint32_t irq_save(void) { return 0U; }
static void irq_restore(uint32_t state) { (void)state; }

static const AppDependencies DEPS = {set_angle, systick_millis, uart_get_error_count,
                                     transmit,  irq_save,       irq_restore};

static void send(const char *hex) {
    uint64_t at = line_free_us > now_us ? line_free_us : now_us;
    unsigned value;

    while (sscanf(hex, "%2x", &value) == 1) {
        at += BYTE_US;
        queue[queue_tail].at_us = at;
        queue[queue_tail].byte = (uint8_t)value;
        queue_tail = (queue_tail + 1U) % QUEUE_MAX;
        hex += 2;
    }
    line_free_us = at;
}

static void run_for(uint64_t duration_us) {
    uint64_t end = now_us + duration_us;

    while (now_us < end) {
        uint64_t next = now_us + BYTE_US;
        advance_to(next < end ? next : end);
        app_poll(&app);
    }
}

int main(void) {
    static char line[2U * QUEUE_MAX];

    if (!app_init(&app, &DEPS)) {
        return 1;
    }
    uart_rx_attach(&app.rx);

    while (fgets(line, sizeof line, stdin) != NULL) {
        if (line[0] == 'S') {
            send(line + 2);
        } else if (line[0] == 'W') {
            run_for(strtoull(line + 2, NULL, 10));
        } else if (line[0] == 'M') {
            masked = line[2] == '1';
            if (!masked && pending) {
                pending = 0;
                interrupt(SR_RXNE | (overrun ? SR_ORE : 0U), pending_byte);
                overrun = 0;
            }
        }
        printf("OK %llu %u %u\n", (unsigned long long)now_us, servo_angle, servo_calls);
        fflush(stdout);
    }
    return 0;
}
