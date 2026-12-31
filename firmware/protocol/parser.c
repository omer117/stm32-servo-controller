#include "protocol/parser.h"

#include "lib/crc16.h"

/*
 * Recovery is reset-and-search: a rejected frame is abandoned and the parser
 * looks for the next AA 55. Bytes already consumed are not rescanned. The one
 * exception is the byte that caused the rejection: if it is 0xAA it is kept as
 * a possible first header byte.
 */
static void resync_on_rejected_byte(PacketParser *parser, uint8_t byte)
{
    parser->state = (byte == PROTOCOL_HEADER_0) ? PARSER_WAIT_55 : PARSER_WAIT_AA;
}

/*
 * Copy the validated frame to the caller. Byte by byte: a struct assignment may
 * become a memcpy call, and the firmware links without a C library.
 */
static void publish(const PacketParser *parser, ProtocolPacket *out)
{
    out->length = parser->packet.length;
    out->command_id = parser->packet.command_id;

    for (uint8_t i = 0U; i < PROTOCOL_MAX_PAYLOAD; i++) {
        out->payload[i] = (i < parser->packet.length) ? parser->packet.payload[i] : 0U;
    }
}

void parser_init(PacketParser *parser, uint32_t timeout_ms)
{
    parser->timeout_ms = timeout_ms;
    parser->last_byte_ms = 0U;
    parser->packet.length = 0U;
    parser->packet.command_id = 0U;

    for (uint8_t i = 0U; i < PROTOCOL_MAX_PAYLOAD; i++) {
        parser->packet.payload[i] = 0U;
    }

    parser_reset(parser);
}

void parser_reset(PacketParser *parser)
{
    parser->state = PARSER_WAIT_AA;
    parser->payload_index = 0U;
    parser->received_crc = 0U;
    parser->calculated_crc = CRC16_CCITT_INIT;
}

bool parser_check_timeout(PacketParser *parser, uint32_t now_ms)
{
    if (parser->state == PARSER_WAIT_AA) {
        return false;
    }

    /* Unsigned subtraction stays correct when the millisecond counter wraps. */
    if ((uint32_t)(now_ms - parser->last_byte_ms) < parser->timeout_ms) {
        return false;
    }

    parser_reset(parser);
    return true;
}

bool parser_feed_byte(PacketParser *parser, uint8_t byte, uint32_t now_ms,
                      ProtocolPacket *packet)
{
    /* A late byte must not complete an expired frame. */
    (void)parser_check_timeout(parser, now_ms);
    parser->last_byte_ms = now_ms;

    switch (parser->state) {
    case PARSER_WAIT_AA:
        if (byte == PROTOCOL_HEADER_0) {
            parser->state = PARSER_WAIT_55;
        }
        break;

    case PARSER_WAIT_55:
        if (byte == PROTOCOL_HEADER_1) {
            parser->calculated_crc = CRC16_CCITT_INIT;
            parser->state = PARSER_READ_LENGTH;
        } else if (byte != PROTOCOL_HEADER_0) {
            parser->state = PARSER_WAIT_AA;
        }
        break;

    case PARSER_READ_LENGTH:
        if (byte > PROTOCOL_MAX_PAYLOAD) {
            resync_on_rejected_byte(parser, byte);
            break;
        }
        parser->packet.length = byte;
        parser->payload_index = 0U;
        parser->calculated_crc = crc16_update(parser->calculated_crc, byte);
        parser->state = PARSER_READ_CMD;
        break;

    case PARSER_READ_CMD:
        parser->packet.command_id = byte;
        parser->calculated_crc = crc16_update(parser->calculated_crc, byte);
        parser->state = (parser->packet.length == 0U) ? PARSER_READ_CRC_LOW
                                                      : PARSER_READ_PAYLOAD;
        break;

    case PARSER_READ_PAYLOAD:
        /* payload_index < length <= PROTOCOL_MAX_PAYLOAD */
        parser->packet.payload[parser->payload_index] = byte;
        parser->payload_index++;
        parser->calculated_crc = crc16_update(parser->calculated_crc, byte);
        if (parser->payload_index >= parser->packet.length) {
            parser->state = PARSER_READ_CRC_LOW;
        }
        break;

    case PARSER_READ_CRC_LOW:
        parser->received_crc = byte;
        parser->state = PARSER_READ_CRC_HIGH;
        break;

    case PARSER_READ_CRC_HIGH:
        parser->received_crc |= (uint16_t)((uint16_t)byte << 8U);
        if (parser->received_crc != parser->calculated_crc) {
            resync_on_rejected_byte(parser, byte);
            break;
        }
        publish(parser, packet);
        parser->state = PARSER_WAIT_AA;
        return true;

    default:
        parser_reset(parser);
        break;
    }

    return false;
}
