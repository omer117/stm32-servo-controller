#ifndef PROTOCOL_H
#define PROTOCOL_H

#include <stddef.h>
#include <stdint.h>

/*
 * Wire constants, the packet type and serialization of the binary UART
 * protocol, see docs/protocol/protocol_specification.md.
 *
 * AA 55 | LENGTH | COMMAND_ID | PAYLOAD (LENGTH bytes) | CRC lo | CRC hi
 */

#define PROTOCOL_HEADER_0    0xAAU
#define PROTOCOL_HEADER_1    0x55U
#define PROTOCOL_MAX_PAYLOAD 32U
#define PROTOCOL_OVERHEAD    6U /* header, length, command ID, CRC */
#define PROTOCOL_MAX_FRAME   (PROTOCOL_OVERHEAD + PROTOCOL_MAX_PAYLOAD)
#define PROTOCOL_RESPONSE_BIT 0x80U

typedef enum {
    CMD_SET_ANGLE = 0x01,
    CMD_GET_ANGLE = 0x02,
    CMD_PING = 0x03,
    CMD_GET_STATUS = 0x04,
    CMD_SET_LIMITS = 0x05
} ProtocolCommand;

/* First payload byte of every response. */
typedef enum {
    STATUS_OK = 0x00,
    STATUS_UNKNOWN_CMD = 0x01,
    STATUS_INVALID_LENGTH = 0x02,
    STATUS_OUT_OF_RANGE = 0x03,
    STATUS_INVALID_STATE = 0x04
} ProtocolStatus;

typedef struct {
    uint8_t length;     /* payload bytes, 0..PROTOCOL_MAX_PAYLOAD */
    uint8_t command_id;
    uint8_t payload[PROTOCOL_MAX_PAYLOAD]; /* bytes past length are 0 */
} ProtocolPacket;

/*
 * Encode *packet as one wire frame in buffer, byte by byte.
 *
 * Returns the number of bytes written (PROTOCOL_OVERHEAD + packet->length), or
 * 0 if packet or buffer is NULL, packet->length exceeds PROTOCOL_MAX_PAYLOAD,
 * or capacity is too small. On 0 the buffer is not modified.
 *
 * packet and buffer must not overlap. Nothing is transmitted.
 */
size_t protocol_serialize(const ProtocolPacket *packet, uint8_t *buffer, size_t capacity);

#endif /* PROTOCOL_H */
