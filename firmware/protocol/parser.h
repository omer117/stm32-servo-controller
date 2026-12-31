#ifndef PARSER_H
#define PARSER_H

#include "protocol/protocol.h"

#include <stdbool.h>
#include <stdint.h>

/*
 * Hardware-independent packet parser: turns a byte stream into validated
 * frames. It checks framing, length and CRC only. Command IDs and payload
 * contents are the dispatcher's job.
 *
 * All storage is inside the caller's objects; each PacketParser is
 * independent. Not reentrant: use one instance from one context only.
 */

/* Initial value for the inter-byte timeout, not a measured requirement. */
#define PARSER_DEFAULT_TIMEOUT_MS 20U

typedef enum {
    PARSER_WAIT_AA = 0,
    PARSER_WAIT_55,
    PARSER_READ_LENGTH,
    PARSER_READ_CMD,
    PARSER_READ_PAYLOAD,
    PARSER_READ_CRC_LOW,
    PARSER_READ_CRC_HIGH
} ParserState;

/* Internal to the parser: do not write these fields. */
typedef struct {
    ParserState state;
    ProtocolPacket packet; /* work area, unvalidated while parsing */
    uint8_t payload_index;
    uint16_t received_crc;
    uint16_t calculated_crc;
    uint32_t last_byte_ms;
    uint32_t timeout_ms;
} PacketParser;

/*
 * Set up a parser. timeout_ms is the inter-byte timeout and must be at least 1;
 * normally PARSER_DEFAULT_TIMEOUT_MS.
 */
void parser_init(PacketParser *parser, uint32_t timeout_ms);

/* Drop any partial frame and search for a header again. Keeps the timeout. */
void parser_reset(PacketParser *parser);

/*
 * Process one received byte.
 *
 * now_ms is the arrival time of the byte, or an approximation from the time it
 * was consumed. Timestamps must not go backwards (uint32_t wrap is fine). If
 * the timeout has passed since the previous byte, the partial frame is dropped
 * first and this byte is processed as new input.
 *
 * Returns true only when this byte completes a frame with a correct CRC. The
 * frame is then copied to *packet, which the caller owns. When false is
 * returned *packet is not touched.
 */
bool parser_feed_byte(PacketParser *parser, uint8_t byte, uint32_t now_ms,
                      ProtocolPacket *packet);

/*
 * Drop a partial frame if timeout_ms or more has passed since its last byte.
 * Call it also while no bytes arrive. Returns true if a frame was dropped.
 */
bool parser_check_timeout(PacketParser *parser, uint32_t now_ms);

#endif /* PARSER_H */
