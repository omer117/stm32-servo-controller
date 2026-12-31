#include "protocol/protocol.h"

#include "lib/crc16.h"

size_t protocol_serialize(const ProtocolPacket *packet, uint8_t *buffer, size_t capacity)
{
    /* All checks come before the first write. The length check also bounds
     * every later read of packet->payload. */
    if (packet == NULL || buffer == NULL || packet->length > PROTOCOL_MAX_PAYLOAD) {
        return 0U;
    }

    const size_t size = PROTOCOL_OVERHEAD + (size_t)packet->length;

    if (capacity < size) {
        return 0U;
    }

    uint16_t crc = CRC16_CCITT_INIT;
    size_t n = 0U;

    buffer[n++] = PROTOCOL_HEADER_0;
    buffer[n++] = PROTOCOL_HEADER_1;

    buffer[n++] = packet->length;
    crc = crc16_update(crc, packet->length);
    buffer[n++] = packet->command_id;
    crc = crc16_update(crc, packet->command_id);

    for (uint8_t i = 0U; i < packet->length; i++) {
        buffer[n++] = packet->payload[i];
        crc = crc16_update(crc, packet->payload[i]);
    }

    buffer[n++] = (uint8_t)(crc & 0xFFU);
    buffer[n++] = (uint8_t)(crc >> 8U);

    return n;
}
