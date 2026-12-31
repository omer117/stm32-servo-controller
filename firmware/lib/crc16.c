#include "lib/crc16.h"

#define CRC16_POLY 0x1021U
#define CRC16_MSB  0x8000U

uint16_t crc16_update(uint16_t crc, uint8_t byte)
{
    crc ^= (uint16_t)((uint16_t)byte << 8U);

    for (uint8_t bit = 0U; bit < 8U; bit++) {
        if ((crc & CRC16_MSB) != 0U) {
            crc = (uint16_t)((uint16_t)(crc << 1U) ^ CRC16_POLY);
        } else {
            crc = (uint16_t)(crc << 1U);
        }
    }

    return crc;
}

uint16_t crc16_ccitt(const uint8_t *data, size_t length)
{
    uint16_t crc = CRC16_CCITT_INIT;

    for (size_t i = 0U; i < length; i++) {
        crc = crc16_update(crc, data[i]);
    }

    return crc;
}
